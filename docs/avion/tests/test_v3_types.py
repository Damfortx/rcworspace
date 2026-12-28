"""Prueba de integración v3: cada tipo de la galería, del diseño a las piezas, el ZIP y los planos de foam.

Uso (desde la raíz, con un servidor propio en PUERTO):
  nice -n 15 .venv/bin/python docs/avion/tests/test_v3_types.py PUERTO [--spans def|sample|all] [--types a,b] [--only a.min,b.max] [--no-export] [--no-foam] [--out CARPETA] [--table]
Diseños: docs/avion/tests/designs/*.json (los genera gen_v3_types.mjs). Por diseño comprueba:
  - /stats y /build responden; datos de vuelo de la página (v3_preview_dump.mjs) = los del servidor;
  - cada pieza: un solo sólido válido, malla cerrada, volumen de malla = volumen del sólido, cabe en la cama, sin avisos;
  - ninguna pareja de piezas impresas se solapa > 1 mm³ (mallas por puntos; si hay duda, booleana exacta con los STEP del ZIP);
  - vista previa y piezas reales: mismos ids y misma caja (≤ 1 mm, más el largo de la espiga en las juntas; excepciones en SLACK, con su motivo);
  - peso impreso ≤ peso objetivo menos el equipo; tiempo; ZIP con un STL cerrado por pieza; LEEME completo; planos de foam sin errores.
Deja un resultado JSON por diseño en --out (se reutilizan con --table para escribir docs/avion/tests/v3_types.md).
"""
import argparse, glob, io, itertools, json, os, re, struct, subprocess, sys, tempfile, time, urllib.error, urllib.request, zipfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, ROOT)
SAMPLE = ["biplane", "triplane", "sailplane_t", "warbird", "jet_edf", "delta_edf", "canard", "twin", "seaplane", "survey"]   # también con la envergadura mínima y la máxima


# ---------------------------------------------------------------------------------------------------------------- mallas
def weld(V, T):
    u, inv = np.unique(np.round(V, 3), axis=0, return_inverse=True)
    F = inv.ravel()[T]
    return u, F[(F[:, 0] != F[:, 1]) & (F[:, 1] != F[:, 2]) & (F[:, 0] != F[:, 2])]


def open_edges(V, T):
    """Aristas que no tienen su contraria (0 = malla cerrada y bien orientada)."""
    _, F = weld(V, T)
    e = np.vstack([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]).astype(np.int64)
    n = int(e.max()) + 1
    a, ca = np.unique(e[:, 0] * n + e[:, 1], return_counts=True)
    b, cb = np.unique(e[:, 1] * n + e[:, 0], return_counts=True)
    if len(a) == len(b) and (a == b).all():
        return int(np.abs(ca - cb).sum())
    return int(len(np.setxor1d(a, b)))


def mesh_vol(V, T):
    a, b, c = V[T[:, 0]], V[T[:, 1]], V[T[:, 2]]
    return float(np.einsum("ij,ij->i", a, np.cross(b, c)).sum() / 6)


class Mesh:
    """Punto dentro de una malla cerrada: paridad de cruces de un rayo casi paralelo a X, con los triángulos ordenados en una rejilla YZ."""
    D = np.array([1.0, 0.0123, 0.0071])

    def __init__(self, V, F, cell=4.0):
        k = self.D / self.D[0]
        P = np.c_[V[:, 1] - V[:, 0] * k[1], V[:, 2] - V[:, 0] * k[2]]        # proyección a lo largo del rayo
        self.k, self.A, self.B, self.C = k, P[F[:, 0]], P[F[:, 1]], P[F[:, 2]]
        self.xa, self.xb, self.xc = V[F[:, 0], 0], V[F[:, 1], 0], V[F[:, 2], 0]
        d = (self.B[:, 0] - self.A[:, 0]) * (self.C[:, 1] - self.A[:, 1]) - (self.B[:, 1] - self.A[:, 1]) * (self.C[:, 0] - self.A[:, 0])
        ok = np.abs(d) > 1e-12
        for n in ("A", "B", "C", "xa", "xb", "xc"):
            setattr(self, n, getattr(self, n)[ok])
        self.d, self.cell = d[ok], cell
        lo = np.floor(np.minimum(np.minimum(self.A, self.B), self.C) / cell).astype(int)
        hi = np.floor(np.maximum(np.maximum(self.A, self.B), self.C) / cell).astype(int)
        g = {}
        for i, (a, b) in enumerate(zip(lo, hi)):
            for y in range(a[0], b[0] + 1):
                for z in range(a[1], b[1] + 1):
                    g.setdefault((y, z), []).append(i)
        self.g = {q: np.array(v) for q, v in g.items()}

    def inside(self, P):
        P = np.asarray(P, float).reshape(-1, 3)
        q = np.c_[P[:, 1] - P[:, 0] * self.k[1], P[:, 2] - P[:, 0] * self.k[2]]
        out = np.zeros(len(P), bool)
        key = np.floor(q / self.cell).astype(int)
        order = np.lexsort((key[:, 1], key[:, 0]))
        cuts = np.where(np.any(np.diff(key[order], axis=0) != 0, axis=1))[0] + 1
        for grp in np.split(order, cuts) if len(order) else []:
            t = self.g.get(tuple(key[grp[0]]))
            if t is None:
                continue
            for part in np.array_split(grp, max(1, len(grp) * len(t) // 400000)):
                p, x = q[part][:, None], P[part, 0][:, None]
                A, B, C = self.A[t][None], self.B[t][None], self.C[t][None]
                w1 = ((B[..., 0] - A[..., 0]) * (p[..., 1] - A[..., 1]) - (B[..., 1] - A[..., 1]) * (p[..., 0] - A[..., 0])) / self.d[t]
                w2 = ((C[..., 0] - B[..., 0]) * (p[..., 1] - B[..., 1]) - (C[..., 1] - B[..., 1]) * (p[..., 0] - B[..., 0])) / self.d[t]
                w0 = 1 - w1 - w2                                             # w1 ↔ C, w2 ↔ A, w0 ↔ B
                X = w2 * self.xa[t] + w0 * self.xb[t] + w1 * self.xc[t]
                out[part] = (((w0 >= 0) & (w1 >= 0) & (w2 >= 0) & (X > x)).sum(1) % 2) == 1
        return out


def skin(V, F, lo, hi, n=3000):
    """Puntos repartidos por la piel de una pieza, 0,06 mm hacia dentro, dentro de la caja lo–hi."""
    A, B, C = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    k = np.all(np.maximum(np.maximum(A, B), C) >= lo, 1) & np.all(np.minimum(np.minimum(A, B), C) <= hi, 1)
    A, B, C = A[k], B[k], C[k]
    N = np.cross(B - A, C - A)
    ar = np.linalg.norm(N, axis=1)
    ok = ar > 1e-6
    if not ok.any():
        return np.zeros((0, 3))
    A, B, C, N, ar = A[ok], B[ok], C[ok], N[ok] / ar[ok, None], ar[ok]
    rng = np.random.default_rng(2)
    i = np.r_[np.arange(len(A)), rng.choice(len(A), n, p=ar / ar.sum())]
    u, v = rng.random(len(i)), rng.random(len(i))
    f = u + v > 1
    u[f], v[f] = 1 - u[f], 1 - v[f]
    P = A[i] + u[:, None] * (B - A)[i] + v[:, None] * (C - A)[i] - 0.06 * N[i]
    return P[np.all((P > lo) & (P < hi), 1)]


def suspicious(P):
    """Parejas que quizá se solapan: puntos de la piel de una (metidos 0,06 mm) que caen dentro de la otra. [(id, id, puntos, volumen aproximado)]"""
    M, bb, out, n = {}, {k: (v[0].min(0), v[0].max(0)) for k, v in P.items()}, [], 0

    def mesh(k):
        if k not in M:
            M[k] = Mesh(*P[k])
        return M[k]
    rng = np.random.default_rng(1)
    for a, b in itertools.combinations(P, 2):
        lo, hi = np.maximum(bb[a][0], bb[b][0]), np.minimum(bb[a][1], bb[b][1])
        if (hi - lo < 0.02).any():
            continue
        n += 1
        Qa, Qb = skin(*P[a], lo, hi), skin(*P[b], lo, hi)
        c = int(mesh(b).inside(Qa).sum() if len(Qa) else 0) + int(mesh(a).inside(Qb).sum() if len(Qb) else 0)
        if c:
            R = rng.uniform(lo, hi, (20000, 3))
            k = mesh(a).inside(R)
            est = float(mesh(b).inside(R[k]).sum() if k.any() else 0) / len(R) * float(np.prod(hi - lo))
            out.append((a, b, c, est))
    return out, n


def stl(data):
    n = struct.unpack("<I", data[80:84])[0]
    if len(data) != 84 + 50 * n:
        raise ValueError("STL no binario o truncado")
    a = np.frombuffer(data, np.dtype([("n", "<3f4"), ("v", "<9f4"), ("a", "<u2")]), n, 84)["v"].reshape(-1, 3).astype(float)
    return a, np.arange(len(a)).reshape(-1, 3)


# ---------------------------------------------------------------------------------------------------------------- comparación con la página
STATS = [("wing_area_dm2", "S_dm2", .011), ("aspect_ratio", "AR", .011), ("mac", "MAC", .11), ("mac_x", "x_le_MAC", .11), ("cg_x", "cg_x", .11), ("cg_min", "cg_min", .11),
         ("cg_max", "cg_max", .11), ("wing_loading", "loading", .11), ("htail_area_dm2", "Sh_dm2", .011), ("vh", "Vh", .0011), ("vtail_area_dm2", "Sv_dm2", .011), ("vv", "Vv", .00011),
         ("np_x", "np_x", .11), ("static_margin", "static_margin", .0021), ("s_total_dm2", "s_total_dm2", .011), ("cubic_loading", "cubic_loading", .011),
         ("stall_kmh", "stall_kmh", .11), ("vc", "vc", .0011), ("prop_clearance", "prop_clearance", .36)]
# piezas que la vista previa dibuja a propósito más sencillas: (patrón de id, mm que la real puede sobresalir, mm que puede quedarse corta, motivo).
# Lo que sobresale entra SIEMPRE en otra pieza (espigas) y lo que falta queda dentro de otra (recortes): por fuera no se ve ninguna diferencia.
SLACK = [
    (r"canopy$", 21.0, 2.0, "la pieza real lleva además la franja de lomo y la lengüeta (dentro del fuselaje); en el barril de carreras el lomo es muy ancho"),
    (r"hatch$", 6.0, 1.0, "en un morro que baja, la tapa llega un poco por debajo de la línea más ancha; la previa la dibuja hasta ella"),
    (r"fus_\d", 12.0, 1e3, "el manguito de la junta sigue la curva del trozo vecino (en el ballena y el velero antiguo, el lomo sube de golpe); borde de la cabina abierta (2 mm); recortes de la cabina, la tapa y el ala (en las deltas el ala hace de panza): la previa dibuja el fuselaje entero"),
    (r"(strut|cabane\d?|tipstrut|float_leg)_", 7.5, 2.0, "espigas que entran en las alas o el fuselaje"),
    (r"nacelle_", 7.5, 60.0, "espiga del pilón; la cola de la góndola que queda dentro del ala se recorta"),
    (r"pylon$", 7.5, 1.0, "zapata que entra en el fuselaje"),
    (r"cowl$", 8.5, 2.5, "faldón de 8 mm que tapa el rebaje del morro"),
    (r"headrest$", 1.0, 8.0, "la punta final del apoyacabezas se afila hasta perderse en el lomo"),
    (r"(tail_skid|skid_1|windscreen)$", 8.5, 8.5, "lengüeta que entra en el fuselaje"),
    (r"(aileron|flap|elevator|rudder)\d?[RL]?_", 1.6, 1.6, "los dos lados buscan el huelgo del mando a saltos de 1,5 mm"),
    (r"intake_", 2.5, 2.5, "pestaña interior de la toma"),
    (r"\w+_key$", 5.0, 5.0, "queda por dentro; su largo depende de dónde arranca el mando vecino"),
    (r"gear_block", 7.5, 1.0, "el bloque sigue la curva de la panza por dentro"),
    (r"(boom_mount|tail_mount)", 8.0, 2.0, "espigas que entran en el ala o la cola"),
    (r"vtail[RL]?_1$", 2.5, 7.0, "la espiga sigue la flecha de la deriva; la base copia la curva de la superficie donde se apoya"),
    (r"htail_[RL]\d$", 1.0, 7.5, "raíz recortada por el tubo de escape (dentro del fuselaje) o punta recortada por el soporte del tubo de cola"),
]


def base_id(i):
    return re.sub(r"(\d)[a-f]$", r"\1", i)


def off(k, P, R, tenon):
    """(mm fuera de tolerancia o 0, peor desvío que cuenta o None) de la caja de la pieza k: P = vista previa, R = real."""
    k = re.sub(r"^(fus)_[RL](\d)", r"\1_\2", re.sub(r"^(canopy|cowl|headrest|windscreen|tail_skid|skid_1|gear_block_N|hatch)_[RL]$", r"\1", k))      # dos cuerpos: la pieza de cada uno, como la de un avión normal
    up, dn = next(((g, s) for rx, g, s, _ in SLACK if re.match(rx, k)), (1.0, 1.0))
    grow = [a - b for a, b in zip(P[0], R[0])] + [b - a for a, b in zip(P[1], R[1])]                     # > 0: la real sobresale
    joint = re.match(r"(wing[23]?|htail)_[RL]\d|vtail[RL]?_\d|fus_\d|float_[RL]\d", k)
    ax = (0,) if k[0] == "f" else (2,) if k[0] == "v" else (1, 2) if k[0] == "h" else (1,)                # por ahí asoma la espiga de la junta (cola en V: en Y y en Z)
    rest = [g for i, g in enumerate(grow) if not (joint and 0 < g <= tenon + 1.0 and i % 3 in ax)]
    bad = [abs(g) for g in rest if abs(g) > (up if g > 0 else dn)]
    return max(bad, default=0.0), max(map(abs, rest), default=0.0) if up == dn == 1.0 else None


def recheck(bad, tenon=12):
    """Vuelve a juzgar las cajas guardadas de una pasada anterior con las tolerancias de SLACK de ahora (las dos cajas van en el mensaje)."""
    keep, num = [], r"\(([-\d., ]+)\)–\(([-\d., ]+)\)"
    for m in bad:
        q = re.match(r"caja de (\S+): .*previa " + num + ", real " + num, m)
        if q:
            B = [[float(v) for v in q[i].split(",")] for i in range(2, 6)]
            if not off(q[1], B[:2], B[2:], tenon)[0]:
                continue
        keep.append(m)
    return keep


def compare(pre, real, tenon):
    """Ids y cajas de la vista previa contra las piezas reales. [(texto)] de diferencias y peor desvío."""
    R = {}
    for p in real:
        if p.get("group") == "radio":                                        # cuernos, bandeja y guías: el servidor pone los servos aunque nadie los pida; la vista previa los dibuja aparte
            continue
        b = R.setdefault(base_id(p["id"]), [[1e9] * 3, [-1e9] * 3])
        b[0] = [min(x, y) for x, y in zip(b[0], p["bbox"][0])]
        b[1] = [max(x, y) for x, y in zip(b[1], p["bbox"][1])]
    P = {p["id"]: p for p in pre}
    if "duct_tail" in P and "duct_tail_1" in R:                              # el tubo de escape largo sale en dos
        a, b = R.pop("duct_tail_1"), R.pop("duct_tail_2")
        R["duct_tail"] = [[min(x, y) for x, y in zip(a[0], b[0])], [max(x, y) for x, y in zip(a[1], b[1])]]
    out = [f"sólo en la vista previa: {', '.join(sorted(set(P) - set(R)))}"] if set(P) - set(R) else []
    if set(R) - set(P):
        out.append(f"sólo en las piezas: {', '.join(sorted(set(R) - set(P)))}")
    worst = 0.0
    for k in sorted(set(P) & set(R)):
        o, w = off(k, P[k]["bbox"], R[k], tenon)
        worst = max(worst, w or 0.0)
        if o:
            f = lambda b: "–".join("(" + ", ".join(f"{v:.1f}" for v in q) + ")" for q in b)
            out.append(f"caja de {k}: {o:.1f} mm (previa {f(P[k]['bbox'])}, real {f(R[k])})")
    return out, worst


def leeme(txt, pieces, d, v3):
    """¿El LEEME trae todo lo que hace falta?"""
    no = [s for s in ("1) PIEZAS", "2) LARGUEROS", "4) ORDEN DE PEGADO", "5) CONSEJOS", "CG") if s not in txt and not (d.get("type") == "flying_wing")]
    miss = [p["name"] for p in pieces if p["name"] not in txt]
    no += [f"no cita {len(miss)} piezas ({miss[0]}…)"] if miss else []
    if re.search(r"\bnan\b|None|undefined|\{[a-z_]+\}", txt):
        no.append("trae «nan», «None» o un hueco sin rellenar")
    if "NO CABE" in txt:
        no.append("dice que hay piezas que no caben")
    if v3:
        g = {p["group"] for p in pieces}
        for grp, word in (("strut", "ontante"), ("canopy", "abina"), ("cowl", "arenado|ancada"), ("nacelle", "óndola"), ("boom_mount", "ubos? de cola"), ("wheel", "ren"), ("float", "lotador"), ("duct", "urbina")):
            if grp in g and not re.search(word, txt.split("4) ORDEN")[-1]) and not (grp == "strut" and "ornapunta" in txt) and not (grp == "nacelle" and re.search("ilón|urbina", txt)):
                no.append(f"no explica cómo se monta «{grp}»")
        if (d.get("engines") or {}).get("layout", "nose") != "none" and "OTRAS COSAS" not in txt:
            no.append("sin lista de compra")
        if d.get("paint") and "COLORES" not in txt:
            no.append("sin guía de colores")
    return no


# ---------------------------------------------------------------------------------------------------------------- un diseño
def post(port, path, body, timeout=1800):
    r = urllib.request.Request(f"http://127.0.0.1:{port}/api/plane/{path}", json.dumps(body).encode(), {"Content-Type": "application/json"})
    try:
        return urllib.request.urlopen(r, timeout=timeout).read()
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"/{path} → {e.code}: {e.read().decode(errors='replace')[:300]}")


def exact(pairs, zf, build):
    """Volumen común exacto de cada pareja, con los sólidos STEP del ZIP devueltos a su sitio."""
    from mech3d import aircraft as A
    from mech3d import aircraft_body as body
    from build123d import import_step
    names = sorted(n for n in zf.namelist() if n.endswith(".step"))
    S = {}

    def solid(k):
        if k not in S:
            i = next(i for i, p in enumerate(build["pieces"]) if p["id"] == k)
            with tempfile.NamedTemporaryFile(suffix=".step") as f:
                f.write(zf.read(names[i]))
                f.flush()
                q = import_step(f.name)
            M = np.array(build["pieces"][i]["print_matrix"]).reshape(4, 4).T
            U, _, Vt = np.linalg.svd(M[:3, :3])
            Mi = np.eye(4)
            Mi[:3, :3] = (U @ Vt).T
            Mi[:3, 3] = -(U @ Vt).T @ M[:3, 3]
            S[k] = q.transform_shape(A.Matrix(Mi.tolist())) if np.linalg.det(M[:3, :3]) > 0 else None
        return S[k]
    out = []
    for a, b, c, est in pairs:
        v = None
        try:
            x, y = solid(a), solid(b)
            if x is not None and y is not None:
                r = body.boolean("common", x, [y])
                v = sum(s.volume for s in r.solids()) if r is not None else 0.0
        except Exception as e:
            print(f"      (booleana {a} ∩ {b}: {type(e).__name__}: {e})")
        out.append((a, b, est if v is None else v, v is not None))
    return out


def check(port, typ, q, d, pre, T):
    from mech3d import aircraft as A
    res = {"type": typ, "span": q, "mm": d["wing"]["span"], "bad": [], "note": [], "load": os.getloadavg()[0]}
    bad, note = res["bad"], res["note"]
    tenon = (d.get("print") or {}).get("tenon_len", 12)
    st = json.loads(post(port, "stats", d))
    fw = d.get("type") == "flying_wing"
    v3 = pre["v3"]
    if not fw:
        for s, p, tol in STATS:
            a, b = st.get(s), pre["stats"].get(p)
            if (a is None) != (b is None) or (a is not None and abs(a - b) > tol):
                bad.append(f"dato {s}: página {b} ≠ servidor {a}")
    t0 = time.time()
    r = json.loads(post(port, "build", d))
    res["t"], res["t_srv"] = round(time.time() - t0, 1), r["time_s"]
    P = r["pieces"]
    res.update(pieces=len(P), mass=r["stats"]["print_mass_g"], target=d["mass"]["target_g"], warnings=r["warnings"])
    if len({p["id"] for p in P}) != len(P) or len({p["name"] for p in P}) != len(P):
        bad.append("ids o nombres repetidos")
    bad += [f"aviso: {w}" for w in r["warnings"]]
    G = {}
    for p in P:
        V, F = np.array(p["mesh"]["v"], float).reshape(-1, 3), np.array(p["mesh"]["i"]).reshape(-1, 3)
        G[p["id"]] = (V, F)
        bad += [f"{p['id']}: {w}" for w in p["warn"]]
        oe, mv = open_edges(V, F), mesh_vol(V, F)
        if oe:
            bad.append(f"{p['id']}: malla abierta ({oe} aristas)")
        if abs(mv - p["volume"]) > 0.02 * p["volume"] + 20:
            bad.append(f"{p['id']}: volumen de malla {mv:.0f} ≠ sólido {p['volume']:.0f}")
        if p["volume"] < 60:
            bad.append(f"{p['id']}: casi vacía ({p['volume']:.0f} mm³)")
    if r["stats"]["print_mass_g"] > d["mass"]["target_g"]:
        bad.append(f"peso impreso {res['mass']:.0f} g > objetivo {res['target']:.0f} g")
    if v3:
        diff, res["dev"] = compare(pre["pieces"], P, tenon)
        bad += diff
    elif {p["id"] for p in pre["pieces"]} != {p["id"] for p in P}:
        note.append("ids distintos de la vista previa (clásico v2): " + ", ".join(sorted({p["id"] for p in pre["pieces"]} ^ {p["id"] for p in P})))
    res["mass_pre"] = round(sum(p["mass_g"] for p in pre["pieces"]))
    sus, res["pairs"] = suspicious(G)
    zf = None
    if T["export"]:
        t0 = time.time()
        zf = zipfile.ZipFile(io.BytesIO(post(port, "export", {"design": d, "format": "both" if sus else "stl"})))
        res["t_zip"] = round(time.time() - t0, 1)
        names = sorted(n for n in zf.namelist() if n.endswith(".stl"))
        if len(names) != len(P):
            bad.append(f"ZIP: {len(names)} STL para {len(P)} piezas")
        for n, p in zip(names, P):
            V, F = stl(zf.read(n))
            if open_edges(V, F) > 0 or abs(mesh_vol(V, F) - p["volume"]) > 0.02 * p["volume"] + 20:
                bad.append(f"ZIP: {n} abierto o con otro volumen ({open_edges(V, F)} aristas, {mesh_vol(V, F):.0f} ≠ {p['volume']:.0f} mm³)")
            s, bed = np.sort((V.max(0) - V.min(0))[:2]), np.sort(d["print"]["bed"][:2])
            if (s > bed + 0.6).any() or V[:, 2].max() - V[:, 2].min() > d["print"]["bed"][2] + 0.6 or abs(V[:, 2].min()) > 0.1:
                bad.append(f"ZIP: {n} se sale de la cama o no toca su fondo")
        bad += [f"LEEME: {x}" for x in leeme(zf.read("LEEME.txt").decode("utf-8"), P, d, v3)]
    res["sus"] = len(sus)
    ex = exact(sus, zf, r) if sus and zf else [(a, b, e, False) for a, b, _, e in sus]
    res["overlap"] = round(max([v for _, _, v, _ in ex] + [0.0]), 2)
    # los 8 tipos de v2 sin print.fit tienen que dar las MISMAS piezas que antes de v3 (regress_v2.py): sus defectos de entonces se apuntan. Los nuevos
    # (print.fit = 2, lo pone la galería) no se pueden solapar
    old = bad if v3 else note
    tie = {p["id"]: 1.05 * p["info"]["ties"]["mm3"] + 2 for p in P if (p.get("info") or {}).get("ties")}      # tiritas que se cortan al armar (aircraft.ties)
    (bad if d["print"].get("fit") == 2 else old).extend(f"solape {a} ∩ {b}: {v:.1f} mm³{'' if e else ' (aprox.)'}" for a, b, v, e in ex if v > 1.0 + tie.get(a, 0) + tie.get(b, 0))
    if T["foam"]:
        t0 = time.time()
        f = json.loads(post(port, "foam", dict(d, construction="foam")))
        res["t_foam"], res["sheets"] = round(time.time() - t0, 1), len(f["sheets"])
        if not f["sheets"] or not sum(len(s.get("parts") or []) for s in f["sheets"]):
            bad.append("foam: sin planos")
        old += [f"foam: {w['msg']}" for w in f.get("warnings_detail") or [] if w.get("lvl") == "bad"]
    return res


def table(rows, path):
    for r in rows:
        r["bad"] = recheck(r["bad"])
    rows.sort(key=lambda r: (r["type"], ["min", "def", "max"].index(r["span"])))
    good = sum(1 for r in rows if not r["bad"])
    L = ["# Tipos v3 construidos de verdad", "",
         f"Lo escribe `docs/avion/tests/test_v3_types.py PUERTO --table`. {good}/{len(rows)} diseños sin fallos. Tiempos con 3 procesos y prioridad baja; «carga» = carga media de la máquina al empezar.",
         "«Desvío» = diferencia entre la caja de cada pieza en la vista previa y la de la pieza real, sin contar las espigas y recortes que quedan dentro de otra pieza (lista SLACK del programa).", "",
         "| Tipo | Envergadura | Piezas | Impreso / objetivo (g) | Previa (g) | Desvío máx (mm) | Solape máx (mm³) | /build (s) | /export (s) | Foam: planchas (s) | Carga | Resultado |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        bad, old = r["bad"], [n for n in r["note"] if not n.startswith("ids ")]
        L.append(f"| {r['type']} | {r['mm']:.0f} ({r['span']}) | {r.get('pieces', '–')} | {r.get('mass', 0):.0f} / {r.get('target', 0):.0f} | {r.get('mass_pre', '–')} | " +
                 (f"{r['dev']:.1f} | " if "dev" in r else "v2 | ") +
                 f"{r.get('overlap', '–')} | {r.get('t_srv', '–')} | {r.get('t_zip', '–')} | {r.get('sheets', '–')} ({r.get('t_foam', '–')}) | {r['load']:.0f} | " +
                 ("bien" + ("; heredado de v2: " + "; ".join(old) if old else "") if not bad else "FALLA: " + "; ".join(bad[:4]).replace("|", "/") + (f" (+{len(bad) - 4})" if len(bad) > 4 else "")) + " |")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")
    print(f"{good}/{len(rows)} bien → {path}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("port", type=int)
    ap.add_argument("--spans", default="sample", choices=["def", "sample", "all", "extra"])
    ap.add_argument("--types", default="")
    ap.add_argument("--only", default="", help="diseños sueltos: biplane.max,canard.min")
    ap.add_argument("--no-export", action="store_true")
    ap.add_argument("--no-foam", action="store_true")
    ap.add_argument("--out", default=os.path.join(tempfile.gettempdir(), "v3_types"))
    ap.add_argument("--table", action="store_true", help="sólo escribe la tabla con los resultados que ya hay en --out")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    if not a.table:
        only = [t for t in a.types.split(",") if t]
        todo = {}
        for f in sorted(glob.glob(os.path.join(HERE, "designs", "*.json"))):
            j = json.load(open(f, encoding="utf-8"))
            if only and j["type"] not in only:
                continue
            for q, d in j["designs"].items():
                if a.only:
                    if f"{j['type']}.{q}" in a.only.split(","):
                        todo[f"{j['type']}.{q}"] = d
                    continue
                if a.spans == "all" or (q == "def" and a.spans != "extra") or (a.spans in ("sample", "extra") and q != "def" and j["type"] in SAMPLE):
                    todo[f"{j['type']}.{q}"] = d
        with tempfile.TemporaryDirectory(dir=a.out) as tmp:
            fi, fo = os.path.join(tmp, "in.json"), os.path.join(tmp, "out.json")
            json.dump(todo, open(fi, "w"))
            subprocess.run(["node", os.path.join(HERE, "v3_preview_dump.mjs"), fi, fo], check=True)
            pre = json.load(open(fo))
        nbad = 0
        for k, d in sorted(todo.items(), key=lambda t: (not t[0].endswith(".def"), t[0])):
            typ, q = k.split(".")
            try:
                r = check(a.port, typ, q, d, pre[k], {"export": not a.no_export, "foam": not a.no_foam})
            except Exception as e:
                r = {"type": typ, "span": q, "mm": d["wing"]["span"], "bad": [f"{type(e).__name__}: {e}"], "note": [], "load": os.getloadavg()[0]}
            json.dump(r, open(os.path.join(a.out, k + ".json"), "w"), ensure_ascii=False, indent=1)
            nbad += bool(r["bad"])
            print(f"{'✗' if r['bad'] else '✓'} {k:18s} {r.get('pieces', '–')} piezas {r.get('mass', 0):.0f}/{r.get('target', 0):.0f} g · previa {r.get('mass_pre')} g, {r.get('dev', 0):.1f} mm · solape {r.get('overlap')} "
                  f"({r.get('sus')}/{r.get('pairs')}) · {r.get('t_srv')} s + zip {r.get('t_zip')} + foam {r.get('t_foam')} · carga {r['load']:.0f}", flush=True)
            for b in r["bad"] + [f"nota: {n}" for n in r["note"]]:
                print("     ", b, flush=True)
        print(f"{len(todo) - nbad}/{len(todo)} diseños sin fallos")
    rows = [json.load(open(f, encoding="utf-8")) for f in glob.glob(os.path.join(a.out, "*.*.json"))]
    if a.table:
        table(rows, os.path.join(HERE, "v3_types.md"))
    sys.exit(1 if any(r["bad"] for r in rows) else 0)


if __name__ == "__main__":
    main()
