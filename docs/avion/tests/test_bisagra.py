"""Mandos impresos: ¿giran de verdad sin chocar? Se construyen las piezas, se gira cada mando alrededor de su eje y se mide el volumen que se mete en la parte fija.

  test_bisagra.py choque [tipo…] [@min @def @max @all] [radio] [tape|ca] [rapido] [volumen] [-v]     recorrido con los sólidos de verdad (0 mm³ en todos los ángulos)
                                                                           (y que se monta como dice la guía: por dónde entra la varilla, el alambre en U y el mando desde atrás)
  test_bisagra.py pagina [tipo…] [@all]                                    ¿dice lo mismo la página? tipo de bisagra, varilla, radios y pesos de las varillas
  test_bisagra.py corte  tipo [@tam] --out ARCHIVO.json                    contornos de la sección del ala con el alerón a −25, 0 y +25°
Con MECH3D_ROOT=<carpeta> se mide otra copia del código (la de antes)."""
import json, math, os, sys, time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get("MECH3D_ROOT") or os.path.abspath(os.path.join(HERE, "../../.."))
sys.path.insert(0, ROOT)
os.environ.setdefault("MECH3D_READY", "0")
from mech3d import aircraft as ac, radio_links as rl  # noqa: E402

try:                                                         # un hilo por proceso: así caben varias pruebas a la vez
    from OCP.OSD import OSD_ThreadPool
    OSD_ThreadPool.DefaultPool_s(1)
except Exception:
    pass
DES = os.path.join(HERE, "designs")
TYPES = sorted(f[:-5] for f in os.listdir(DES) if f.endswith(".json"))
EPS = 0.02                                                   # mm³: por debajo es ruido de la booleana


def design(t, size="def", radio=False, hinge=None):
    d = json.loads(json.dumps(json.load(open(f"{DES}/{t}.json"))["designs"][size]))
    if radio:
        d = dict(d, radio=rl.auto_response(json.loads(json.dumps(d)))["radio"])
    if hinge:
        for k in ("wing", "wing2", "wing3", "htail", "vtail"):
            q = d.get(k)
            for c in [v for n, v in (q or {}).items() if n in ("ailerons", "elevons", "elevator", "rudder") and isinstance(v, dict)] + [c for c in (q or {}).get("controls") or []]:
                c["hinge_kind"] = hinge
    return ac.normalize_design(d)


def angles(c, rng=None):
    """Lo mínimo que tiene que girar cada mando (+ = borde de fuga hacia +n)."""
    t = c.type
    lo, hi = (-40, 25) if t == "flap" else (-40, 25) if t == "flaperon" else (-30, 30) if t in ("rudder", "ruddervator") else (-25, 25)
    if rng:
        lo, hi = min(lo, rng[0]), max(hi, rng[1])
    return [lo, hi] if "rapido" in sys.argv else [lo, lo / 2, hi / 2, hi]


SURF = ("wing", "wing2", "wing3", "htail", "vtail")


def build(d, names=SURF):
    """Sólo las superficies (con sus ranuras de servo si las lleva), una a una como los procesos de /build."""
    from mech3d import aircraft_build as ab
    out = []
    for name, key, K, inline in ab._plan(d):
        if name not in names:
            continue
        if key is None:
            out += inline["pieces"]
            continue
        with ab._scope({"key": key, "K": 1, "k": 0}):
            comps = ac._components(d)
        out += next(c for _, c in comps if c.get("_key") == key and not c.get("_skip"))["pieces"]
    return out


def near(sh, fixed, m):
    """Los trozos de las piezas fijas que el mando puede llegar a tocar (así cada giro se mide en un momento)."""
    b, out = sh.bounding_box(), []
    lo, hi = [b.min.X - m, b.min.Y - m, b.min.Z - m], [b.max.X + 2, b.max.Y + m, b.max.Z + m]
    for q in fixed:
        if ac._bb_overlap(sh, q["shape"], m):
            r = q["shape"] & ac._box(lo, hi)
            out += [s for s in (r.solids() if r is not None else []) if abs(s.volume) > 1e-6]
    return out


def turn(sh, a, e, deg):
    from build123d import Axis
    return sh.rotate(Axis(tuple(map(float, a)), tuple(map(float, e))), deg)


def _tess(sh, tol=0.03):
    V, T = sh.tessellate(tol, 0.15)
    return np.array([(v.X, v.Y, v.Z) for v in V]), np.array(T, int)


def _rot(V, a, e, deg):
    """Los puntos V girados deg grados alrededor de la recta (a, e)."""
    e, t = np.asarray(e, float) / np.linalg.norm(e), math.radians(deg)
    P = V - a
    return a + P * math.cos(t) + np.cross(e, P) * math.sin(t) + np.outer(P @ e, e) * (1 - math.cos(t))


def cruzan(VA, TA, VB, TB):
    """¿Alguna arista de la malla A atraviesa un triángulo de la B? (numpy, por bloques)"""
    lo, hi = VA.min(0), VA.max(0)
    X = VB[TB]
    X = X[((X.max(1) >= lo) & (X.min(1) <= hi)).all(1)]
    if not len(X):
        return False
    lo, hi = X.min((0, 1)), X.max((0, 1))
    E = np.unique(np.sort(np.vstack([TA[:, [0, 1]], TA[:, [1, 2]], TA[:, [2, 0]]]), 1), axis=0)
    P, Q = VA[E[:, 0]], VA[E[:, 1]]
    k = ((np.maximum(P, Q) >= lo) & (np.minimum(P, Q) <= hi)).all(1)
    P, Q = P[k], Q[k]
    tl, th = X.min(1), X.max(1)
    for i in range(0, len(P), 400):
        p, q = P[i:i + 400], Q[i:i + 400]
        a, b = np.minimum(p, q)[:, None], np.maximum(p, q)[:, None]
        m, t = np.nonzero(((b >= tl) & (a <= th)).all(2))
        if not len(m):
            continue
        d, A, u, v = q[m] - p[m], X[t, 0], X[t, 1] - X[t, 0], X[t, 2] - X[t, 0]
        h = np.cross(d, v)
        det = (u * h).sum(1)
        ok = np.abs(det) > 1e-12
        f = 1.0 / np.where(ok, det, 1.0)
        w = p[m] - A
        x = f * (w * h).sum(1)
        g = np.cross(w, u)
        y = f * (d * g).sum(1)
        z = f * (v * g).sum(1)
        if (ok & (x >= 0) & (y >= 0) & (x + y <= 1) & (z >= 0) & (z <= 1)).any():
            return True
    return False


class Mesh:
    """Un mando y lo que tiene cerca. Primero se mira con las mallas (tolerancia 0,03 mm: el aire es de 0,5) y sólo si algo se cruza se mide el volumen con los sólidos.
    Con «volumen» se mide siempre con los sólidos (lento)."""

    def __init__(self, sh, fixed):
        self.sh, self.fixed = sh, [q["shape"] for q in fixed if ac._bb_overlap(sh, q["shape"], 60)]
        self.A, self.B = _tess(sh), [_tess(q) for q in self.fixed]
        self.cut = None

    def vol(self, a, e, deg, m):
        V = _rot(self.A[0], a, e, deg) if deg else self.A[0]
        if "volumen" not in sys.argv and not any(cruzan(V, self.A[1], *b) or cruzan(*b, V, self.A[1]) for b in self.B):
            return 0.0
        if self.cut is None:
            self.cut = near(self.sh, [{"shape": q} for q in self.fixed], m)
        return hits(turn(self.sh, a, e, deg) if deg else self.sh, self.cut)


def hits(sh, fixed):
    v = 0.0
    for q in fixed:
        if ac._bb_overlap(sh, q, 0.0):
            r = sh & q
            v += sum(abs(s.volume) for s in r.solids()) if r is not None and hasattr(r, "solids") else 0.0
    return v


def run(t, size, radio, hinge, verb=False):
    t0, d = time.time(), design(t, size, radio, hinge)
    P = build(d)
    tb = time.time() - t0
    from mech3d.aircraft_body import _mesh_open
    # antes de teselar (después, OCC protesta por el polígono de alguna arista diminuta y no es verdad); y la malla del STL, cerrada
    bad = [p["id"] for p in P if not p["shape"].is_valid or len(p["shape"].solids()) != 1]
    bad += [p["id"] + " (malla abierta)" for p in P if "_L" not in p["id"] and _mesh_open(p["shape"])]
    pl = rl.plane_of(d)
    rng = {}
    if radio:
        for q in rl.check(d)["controls"]:
            rng[q["id"]] = q["range"]
    by = {p["id"]: p for p in P}
    out = []
    for cid, c in pl.ctls.items():
        if c.spoiler or c.side == "L":
            continue
        for pid in c.piece_ids():
            p = by.get(pid)
            if p is None:
                out.append({"id": pid, "falta": True}); continue
            Rm = max(abs(v) for v in c.thick(c.sa, c._x(c.sa))) + 4
            own = Mesh(p["shape"], [q for q in P if not q.get("ctrl_piece") and q["group"] == c.kind])
            oth = Mesh(p["shape"], [q for q in P if q["id"] not in c.piece_ids() and (q.get("ctrl_piece") or q["group"] != c.kind)])
            row = {"id": pid, "g": round(grams(p, d), 1), "h": hinge_of(p), "len": round(p["span"][1] - p["span"][0]), "v": {}, "o": {}}
            for deg in [0] + angles(c, rng.get(cid)):
                row["v"][round(deg, 1)] = round(own.vol(c.a, c.e, deg, Rm), 2)
                row["o"][round(deg, 1)] = round(oth.vol(c.a, c.e, deg, c.chord * 0.75), 2)
            if row["h"] == "tape":                               # con cinta el giro sube a la piel de arriba (la derecha en un timón): también tiene que girar así
                A, B = c.skin(c.sa, c._x(c.sa), 1), c.skin(c.sb, c._x(c.sb), 1)
                e = (B - A) / np.linalg.norm(B - A) * (1 if float((B - A) @ c.e) > 0 else -1)
                for deg in angles(c, rng.get(cid)):
                    row["v"][f"piel {deg:g}"] = round(own.vol(A, e, deg, Rm), 2)
            out.append(row)
    roto = sitio(P, d, radio) + montaje(P, d, pl, radio)
    fijas = [(p["id"], round(grams(p, d), 1)) for p in P if not p.get("ctrl_piece") and "_L" not in p["id"]]
    tall = []
    for p in P:                                                  # de pie: que quepa y cuánto queda al aire
        if p.get("ctrl_piece") and p["group"] != "spoiler" and "_L" not in p["id"]:
            sf = p["fx"]["surf"]
            up = np.array([0.0, 0, 1]) if sf.vert else np.array([0.0, 1, 0])
            up = sf.M[:3, :3] @ up if sf.M is not None else up
            h = p["span"][1] - p["span"][0]
            tall.append((p["id"], round(h), h <= d["print"]["bed"][2], *al_aire(p, up)))
    return {"t": t, "size": size, "radio": bool(radio), "fijas": fijas, "tall": tall, "rows": out, "roto": roto, "s": round(time.time() - t0, 1), "tb": round(tb), "bad": bad}


def grams(p, d):
    return ac._mass(dict(p, volume=p["shape"].volume, area=p["shape"].area), ac.DENSITY[p.get("material") or d["print"]["material"]])


def sitio(P, d, radio):
    """El canal no llega a los agujeros de los largueros ni a los servos (0,6 mm de plástico como poco), los servos entran y salen, y la varilla no toca el alambre en U."""
    from mech3d import aircraft_mandos as mn
    out, seen = [], set()
    for p in P:
        fx = p.get("fx") or {}
        if fx.get("type") != "surf" or fx["kind"] in seen:
            continue
        seen.add(fx["kind"])
        sf = fx["surf"]
        for c in fx["ctrls"]:
            if not c.get("rnd"):
                continue
            S = np.linspace(c["sa"], min(c["sb"], sf.L), 15)
            for q in fx["spar_info"]:
                if "p0" not in q:
                    continue
                a, b, k = np.array(q["p0"]), np.array(q["p1"]), 2 if sf.vert else 1
                for s in S:
                    y = s + (sf.z0 if sf.vert else 0)
                    if min(a[k], b[k]) <= y <= max(a[k], b[k]):
                        x = a[0] + (b[0] - a[0]) * (y - a[k]) / max(abs(b[k] - a[k]), 1e-6) * np.sign(b[k] - a[k])
                        v = c["hf"](s)[0] - mn.front(c, s) - x - (q["d"] + d["print"]["clear"]) / 2
                        if v < 0.6:
                            out.append(f"{c['label']}: canal a {v:.2f} mm del larguero")
                            break
            m = c.get("servo_meta")
            if m:                                                # el hueco del servo, en toda su figura (acostado) o en su caja (de pie)
                co = 1.0 if sf.vert else math.cos(sf.dih_at(m["y"]))
                q = [(m["y"] + (g - m["pocket"][2]) * co, x) for t in m.get("tramos") or [] for g, x in ((t[0], t[3]), (t[1], t[5]))] or [(m["y"] + k * m["pocket"][3] / 2, m["pocket"][1]) for k in (-1, 0, 1)]
                v = min([c["hf"](s)[0] - mn.front(c, s) - x for s, x in q if c["sa"] <= s <= c["sb"]] or [9.0])
                if v < 0.6:
                    out.append(f"{c['label']}: canal a {v:.2f} mm del servo")
    if radio:
        from mech3d import radio_build as rb
        res = rl.check(d)
        out += servos(P, res)
        for c, u in rb.u_wires(res):
            h = c.c.get("pin")
            if h and h["span"][0] < u["s"] + u["d"] / 2 + 0.3:
                out.append(f"{c.name}: la varilla empieza a {h['span'][0]:.1f} y el alambre en U acaba en {u['s']:.1f}")
    return out


def servos(P, res):
    """Cada servo del ala y de la cola, puesto en su sitio y sacándolo por abajo (cuerpo, orejas y brazo): no toca el plástico en ningún momento."""
    from mech3d import radio_build as rb
    out = []
    for s in res["servos"]:
        q = res["_rs"].pose.get(s["id"])
        if q is None or s["mount"] == "fuselage" or (s["side"] == "L" and "rapido" in sys.argv):      # (el izquierdo es el espejo del derecho)
            continue
        T, w = q.T, np.asarray(q.meta["abajo"] if q.flat else q.w, float)
        cajas = [((-T["L"] / 2, T["L"] / 2), (-T["W"] / 2, T["W"] / 2), (0, T["H"])), ((-T["ears"] / 2, T["ears"] / 2), (-T["W"] / 2, T["W"] / 2), (T["ear_z"], T["ear_z"] + T["ear_t"]))]
        if q.flat:                                               # el brazo, hacia abajo; y el cable, a los dos lados del fondo (según la marca)
            v = 1.0 if float(q.v @ w) > 0 else -1.0
            e, a, z = T["shaft_off"], T["arm_w"] / 2, T["H"] + T["shaft_h"]
            cajas += [((e - a, e + a), tuple(sorted((-v * a, v * T["W"] / 2))), (T["H"], z + T["arm_t"] / 2))]
            cajas += [(tuple(sorted((k * T["L"] / 2, k * (T["L"] / 2 + 2.0)))), (-2.0, 2.0), (2.0, 4.0)) for k in (1, -1)]
        else:
            w = np.asarray(q.w, float)
        B = [[rb._hex(q.o + w * t, q.u, q.v, q.w, u, y, z) for u, y, z in cajas] for t in (0.0, 2.0, 6.0, 12.0, 25.0)]
        bb = [h.bounding_box() for L in B for h in L]
        lo, hi = [[f(getattr(getattr(b, e), k) for b in bb) + m for k in "XYZ"] for f, e, m in ((min, "min", -1.0), (max, "max", 1.0))]
        cerca = [r for p in P if not p.get("ctrl_piece") and ac._bb_overlap(ac._box(lo, hi), p["shape"], 0.0) for r in [p["shape"] & ac._box(lo, hi)] if r is not None]      # sólo el trozo de alrededor: cada paso, en un momento
        cerca = [k for r in cerca for k in r.solids()]
        if not cerca:
            out.append(f"servo {s['id']}: no hay plástico alrededor")
        for t, L in zip((0.0, 2.0, 6.0, 12.0, 25.0), B):
            for i, h in enumerate(L):
                n = hits(h, cerca)
                if n > 0.05:
                    out.append(f"servo {s['id']}: {('el cuerpo', 'las orejas', 'el brazo', 'el cable', 'el cable')[i]} toca {n:.1f} mm³ a {t:g} mm de su sitio")
    return out


def montaje(P, d, pl, radio):
    """¿Se puede montar como dice la guía? El mando llega desde atrás con el alambre en U ya puesto, y la varilla entra desde fuera por donde se dice, con todo lo demás pegado."""
    from mech3d import aircraft_mandos as mn, radio_build as rb
    by, out, X = {p["id"]: p for p in P}, [], np.array([1.0, 0, 0])
    U = {c.id: u for c, u in rb.u_wires(rl.check(d))} if radio else {}
    for cid, c in pl.ctls.items():
        if c.spoiler or c.side == "L" or not c.c.get("rnd") or not all(i in by for i in c.piece_ids()):
            continue
        mov = [_tess(by[i]["shape"]) for i in c.piece_ids()]
        fix = [_tess(q["shape"]) for q in P if q["group"] == c.kind and not q.get("ctrl_piece") and any(ac._bb_overlap(by[i]["shape"], q["shape"], 60) for i in c.piece_ids())]
        hit = lambda V, T, L: any(cruzan(V, T, *b) or cruzan(*b, V, T) for b in L)
        W = [np.asarray(c._w([X])[0] - c._w([X * 0])[0]) if c.surf.M is not None else X]      # desde atrás, o de atrás a escuadra con la bisagra
        W.append(W[0] - np.asarray(c.e) * float(W[0] @ c.e))
        if all(any(hit(V + w * t, T, fix) for V, T in mov for t in (0.7, 2, 4, 8, 14)) for w in W):
            out.append(f"{c.name}: no entra desde atrás")
        h = c.c.get("pin")
        if h:
            at, (A, B) = mn._way_at(c.surf, h["way"]), mn.rod_ends(c.surf, c.c)
            u, ln = (B - A) / np.linalg.norm(B - A), float(np.linalg.norm(B - A))
            rod = lambda a, b: (lambda q: _tess(c.surf.shape_world(q) if c.surf.M is not None else q))(ac._cyl(a, b, h["d"] / 2))
            if hit(*rod(A, B), fix + mov):
                out.append(f"{c.name}: la varilla choca en su sitio")
            if at is None or at < 0.5:                       # el camino, desde fuera del todo. Por la raíz entra antes de poner la llave y la otra mitad
                own = fix if at is None else [_tess(q["shape"]) for q in P if q["group"] == c.kind and not q.get("ctrl_piece") and "_key" not in q["id"] and "_L" not in q["id"]
                                              and any(ac._bb_overlap(by[i]["shape"], q["shape"], 60) for i in c.piece_ids())]
                if hit(*rod(*((A, B + u * ln) if at is None else (A - u * ln, B))), own + mov):
                    out.append(f"{c.name}: la varilla no entra {'por la punta' if at is None else 'por la raíz'}")
        if cid in U:
            w = U[cid]
            a, b = np.array([w["x"], -w["y"], w["z"]]), np.array([w["x"], w["y"], w["z"]])
            leg = c.skin(w["s"], c._x(w["s"]) + w["leg"], 0) - b
            leg /= np.linalg.norm(leg)
            q = [_tess(ac._cyl(a, b, w["d"] / 2)), _tess(ac._cyl(b, b + leg * w["leg"], w["d"] / 2))]
            if any(hit(V, T, fix) for V, T in q[:1]) or any(hit(V - leg * t, T, mov) for V, T in q for t in (0.0, 1.0, 3.0, w["d"] + 4)):
                out.append(f"{c.name}: el alambre en U no entra en su ranura")
    return out


def al_aire(p, up):
    """mm² de caras que miran hacia abajo a más de 45° de la vertical, sin contar la que se apoya: (total, la mayor de una sola altura)."""
    V, T = p["shape"].tessellate(0.1, 0.3)
    V, T = np.array([(v.X, v.Y, v.Z) for v in V]), np.array(T)
    A, B, C = V[T[:, 0]], V[T[:, 1]], V[T[:, 2]]
    n = np.cross(B - A, C - A)
    a = np.linalg.norm(n, axis=1) / 2
    h = (A + B + C) @ up / 3
    m = (a > 1e-6) & (n @ up / np.maximum(2 * a, 1e-12) < -0.74) & (h > (V @ up).min() + 0.3)
    k = {}
    for x, y in zip(np.round(h[m]), a[m]):
        k[x] = k.get(x, 0.0) + y
    return float(a[m].sum()), sorted(((round(v), int(x)) for x, v in k.items()), reverse=True)[:3]


def hinge_of(p):
    c = p.get("ctrl") or {}
    return "pin" + f"{c['pin']['d']:g}" if c.get("pin") else "ca" if c.get("ca") else "tape"


def slice_at(sh, surf, s):
    """Contornos (cuerda, altura) del corte de un sólido por la estación s del ala: [[contorno, agujeros…]…]"""
    from build123d import Face, Plane
    pl = Plane(origin=(0, 0, surf.z0 + s) if surf.vert else (0, s, 0), x_dir=(1, 0, 0), z_dir=(0, 0, 1) if surf.vert else (0, -1, 0))
    r = sh & Face.make_rect(6000, 6000, pl)
    out = []
    for f in r.faces() if r is not None else []:
        W = []
        for w in [f.outer_wire()] + list(f.inner_wires()):
            L = [[e.position_at(k / (n - 1)) for k in range(n)] for e in w.edges() for n in [2 if e.geom_type.name == "LINE" else 24]]
            P = L.pop(0)
            while L:                                          # se encadenan por las puntas, dándole la vuelta a la que venga al revés
                k, r = min(((k, r) for k in range(len(L)) for r in (0, 1)), key=lambda q: (P[-1] - L[q[0]][-q[1]]).length)
                q = L.pop(k)
                P += q[::-1] if r else q
            W.append([[round(p.X, 3), round(p.Y if surf.vert else p.Z, 3)] for p in P])
        out.append(W)
    return out


def corte(t, size, out, hinge=None):
    """Sección del primer mando del ala a −25, 0 y +25°, en tres sitios: entre orejas, en una oreja y a un cuarto."""
    d = design(t, size, False, hinge)
    P, pl = build(d, ("wing",)), rl.plane_of(d)
    c = next(q for q in pl.ctls.values() if q.kind == "wing" and not q.spoiler and q.side != "L")
    by, h = {p["id"]: p for p in P}, c.c.get("pin") or c.c.get("ca")
    ear = (h["ears"][0][0] if "ears" in h else h["s"][0]) if h else None
    res = {"t": t, "size": size, "kind": hinge_of(by[c.piece_ids()[0]]), "cuts": []}
    for nm, s in (("entre orejas", ear + 0.37 * ((h["ears"][1][0] if "ears" in h else h["s"][1]) - ear) if h else c.sa + 0.3 * (c.sb - c.sa)), ("en una oreja", ear)):
        if s is None:
            continue
        fix = [x for q in P if q.get("span") and not q.get("ctrl_piece") and q["span"][0] < s < q["span"][1] for x in slice_at(q["shape"], c.surf, s)]
        row = {"name": nm, "s": s, "axis": [float(c.hinge_pt(s)[0]), float(c.hinge_pt(s)[2])], "fixed": fix, "mov": {}}
        m = next(by[i] for i in c.piece_ids() if by[i]["span"][0] < s < by[i]["span"][1])
        for deg in (-25, 0, 25):
            row["mov"][deg] = slice_at(turn(m["shape"], c.a, c.e, deg) if deg else m["shape"], c.surf, s)
        res["cuts"].append(row)
    json.dump(res, open(out, "w"))


def pagina(names, sizes, hinge=None):
    """La misma bisagra en la página (mandos.js) y en las piezas (aircraft_mandos.py)."""
    import subprocess
    import tempfile
    from mech3d import aircraft_mandos as mn
    raw = {f"{t}/{s}": json.load(open(f"{DES}/{t}.json"))["designs"][s] for t in names for s in sizes}
    T = tempfile.mkdtemp()
    json.dump(raw, open(T + "/a.json", "w"))
    subprocess.run(["node", os.path.join(HERE, "bisagra.mjs"), T + "/a.json", T + "/b.json", "--rapido"], check=True)
    js, bad, n, kinds = json.load(open(T + "/b.json")), 0, 0, {}
    for k, r in raw.items():
        d = ac.normalize_design(json.loads(json.dumps(r)))
        pl = rl.Plane(d)
        for s, surf in pl.surfs.items():
            P = [c for c in pl.raw[s] if c.get("kind") != "spoiler"]
            J = js[k]["ctrls"].get(s, [])
            if len(P) != len(J):
                bad += 1
                print("MAL ", k, s, len(P), "mandos en Python y", len(J), "en la página")
                continue
            for c, q in zip(P, J):
                n += 1
                p, h = c.get("pin"), c["rnd"]
                A, B = mn.rod_ends(surf, c) if p else (np.zeros(3), np.zeros(3))
                a = ("pin" if p else "ca" if c.get("ca") else "tape", p["d"] if p else 0, p["way"][0] if p else "", len(p["ears"]) if p else len((c.get("ca") or {}).get("s", [])))
                kinds[a[0] + (f" {a[1]:g}" if p else "")] = kinds.get(a[0] + (f" {a[1]:g}" if p else ""), 0) + 1
                b = (q["kind"], q["d"], q["way"], q["n"])
                v = (abs(float(np.linalg.norm(B - A)) - q["len"]), abs(h["R"][0] - q["R0"]), abs(h["R"][-1] - q["R1"]), abs(h["xl"][0] - q["xl0"]), abs(h["xl"][-1] - q["xl1"]))
                if a != b or v[0] > 2.5 or max(v[1:]) > 0.15:
                    bad += 1
                    print("MAL ", k, s, c["label"], a, b, [round(float(x), 2) for x in v], c.get("why"), q["note"])
        R, W = mn.rod_items(d), js[k]["rods"]
        g = (sum(m for m, _ in R), sum(m for m, _ in W))
        if abs(g[0] - g[1]) > 0.1:
            bad += 1
            print("MAL ", k, "varillas", g)
    print("página y piezas:", n, "mandos,", bad, "distintos;", kinds)
    return bad


def main():
    a = sys.argv[1:]
    verb = "-v" in a
    mode = a[0] if a else "choque"
    sizes = [s for s in ("min", "def", "max") if "@" + s in a or "@all" in a] or ["def"]
    names = [t for t in TYPES if t in a] or TYPES
    hinge = "tape" if "tape" in a else "ca" if "ca" in a else None
    if mode == "pagina":
        sys.exit(1 if pagina(names, sizes) else 0)
    if mode == "corte":
        corte(names[0], sizes[0], a[a.index("--out") + 1], hinge)
    if mode == "choque":
        fail = 0
        for t in names:
            for s in sizes:
                r = run(t, s, "radio" in a, hinge, verb)
                w = max([v for q in r["rows"] for v in q.get("v", {}).values()] or [0])
                fo = max([v for q in r["rows"] for v in q.get("o", {}).values()] or [0])
                f = w > EPS or any(q.get("falta") for q in r["rows"]) or bool(r["bad"]) or bool(r["roto"])
                fail += f
                print("MAL " if f else "bien", f"{t}/{s}{'/servos' if r['radio'] else ''}: choque máx {w:.2f} mm³ (con otras piezas {fo:.2f}), {' '.join(q['id'] + '=' + q.get('h', 'FALTA') for q in r['rows'])}, {r['s']} s ({r['tb']} haciéndolas)", r["bad"] or "", r["roto"] or "", flush=True)
                print("     g:", " ".join(f"{q['id']}={q.get('g')}" for q in r["rows"]), " ".join(f"{a}={b}" for a, b in r["fijas"]), flush=True)
                print("     de pie:", " ".join(f"{i} {h}mm{'' if ok else ' NO CABE'} aire={a:.0f}mm² {k}" for i, h, ok, a, k in r["tall"]), flush=True)
                if verb or f:
                    for q in r["rows"]:
                        print("      ", q["id"], q.get("h"), q.get("v"), "otras", q.get("o"), flush=True)
        print("TOTAL", "MAL" if fail else "bien", fail)
        sys.exit(1 if fail else 0)


if __name__ == "__main__":
    main()
