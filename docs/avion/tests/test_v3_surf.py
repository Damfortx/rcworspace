"""Pruebas v3 de superficies e integración (S1): plantas por nodos, varias alas, tipos de cola, encajes, aerodinámica y API.

Uso (desde la raíz):  nice -n 15 .venv/bin/python docs/avion/tests/test_v3_surf.py [geo] [aero] [compat] [api PUERTO] [body] [caso ...]
  geo    → construye cada caso EN ESTE PROCESO y comprueba: sólidos válidos y únicos, solapes ≤ 1 mm³ entre piezas impresas,
           mallas cerradas, simetría derecha/izquierda, que quepan en la cama y que la junta de cada quiebro exista.
  aero   → punto neutro, MAC, áreas y CG contra integrales hechas a mano (numéricas, sin usar el módulo).
  compat → los diseños v1/v2 no activan nada de v3.
  zip    → ZIP de exportación de dos casos.
  api P  → contra un servidor en el puerto P: /stats, /build, /export y /catalog.
Sin «body» se desactiva aircraft_body (sólo superficies). Con nombres de casos se limita la matriz.
"""
import faulthandler, io, json, math, os, sys, time, traceback, urllib.request, zipfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
os.environ.setdefault("MECH3D_PLANE_WORKERS", "3")
if "body" not in sys.argv:
    os.environ["MECH3D_PLANE_NOBODY"] = "1"
sys.path.insert(0, ROOT)
import signal
faulthandler.register(signal.SIGUSR1)
import numpy as np
from mech3d import aircraft as A
from mech3d import aircraft_build as B

FAILS, N = [], [0]


def ok(c, msg):
    N[0] += 1
    if not c:
        FAILS.append(msg)
        print("   FALLO:", msg, flush=True)
    return c


def mg(*ds):
    out = {}
    for d in ds:
        out = A._merge(out, d) if out else json.loads(json.dumps(d))
    return out


T = {"cuts": {"wing": [167, 333], "htail": [], "vtail": [], "fuselage": [190, 380, 570]}}
# para ir rápido: los casos de cola llevan un ala sencilla y corta; los de planta, sin fuselaje ni cola (los «completos» llevan todo)
SOLO = {"fuselage": {"on": False}, "vtail": {"on": False}, "htail": {"on": False}}
FAST = {"wing": {"span": 420, "structure": {"mode": "solid"}, "spars": [], "ailerons": {"on": False}}, "cuts": {"wing": [], "fuselage": [200, 400, 560]}}
CASES = {
    # --- plantas
    "poliedro": mg(T, {"wing": {"shape": "panels", "dihedral": 0, "panels": [{"y": 250, "chord": 190, "x": 5, "dihedral": 10}]}, "cuts": {"wing": [125, 375]}}),
    "gaviota": mg(T, SOLO, {"wing": {"shape": "panels", "dihedral": 16, "panels": [{"y": 150, "chord": 200, "x": 0, "dihedral": 1}], "tip": "round"}, "cuts": {"wing": [325]}}),
    "gaviota_inv": mg(T, {"wing": {"shape": "panels", "dihedral": -12, "z": -5, "panels": [{"y": 140, "chord": 195, "x": 5, "dihedral": 6}],
                                   "ailerons": {"start": 0.2, "end": 0.95}}, "cuts": {"wing": [320]}}),
    "doble_flecha": mg(T, SOLO, {"wing": {"shape": "panels", "dihedral": 2, "root_chord": 260, "x": 120, "sweep": 130, "tip_chord": 90, "span": 800,
                                    "panels": [{"y": 130, "chord": 190, "x": 70, "dihedral": 2}]}, "cuts": {"wing": [200]}}),
    "eliptica": mg(T, {"wing": {"shape": "elliptic", "root_chord": 210}, "htail": {"shape": "elliptic"}, "cuts": {"wing": [160, 310]}}),
    "redonda": mg(T, SOLO, {"wing": {"tip": "round"}, "htail": {"on": True, "tip": "round"}}),
    "raked": mg(T, SOLO, {"wing": {"tip": "raked"}, "htail": {"on": True, "tip": "raked"}}),
    "incidencia": mg(T, {"wing": {"incidence": 2.5}, "htail": {"incidence": -1.5}}),
    "poliedro_esqueleto_servo": mg(T, SOLO, {"wing": {"shape": "panels", "dihedral": 2, "panels": [{"y": 250, "chord": 185, "x": 5, "dihedral": 9}],
        "structure": {"mode": "skeleton"}, "controls": [{"id": "a", "type": "aileron", "start": 0.55, "end": 0.95, "servo": {"on": True, "size": "5g"}},
                                                         {"id": "f", "type": "flap", "start": 0.12, "end": 0.45}]}, "cuts": {"wing": [125, 375]}}),
    "poliedro_pasadores": mg(T, SOLO, {"wing": {"shape": "panels", "dihedral": 2, "panels": [{"y": 250, "chord": 185, "x": 5, "dihedral": 9}],
        "structure": {"mode": "geodesic"}}, "print": {"joint": "pins"}, "cuts": {"wing": [125, 375]}}),
    # --- alas
    "biplano": mg(T, {"wing": {"z": -25, "span": 900}, "wing2": {"on": True, "role": "upper", "span": 960, "z": 130, "x": 105, "tip": "round",
        "ailerons": {"on": True, "start": 0.5, "end": 0.9}}, "cuts": {"wing": [150, 300], "wing2": [160, 320]}}),
    "triplano": mg(T, {"wing": {"z": -30, "span": 700}, "wing2": {"on": True, "role": "upper", "span": 760, "z": 230, "x": 100},
        "wing3": {"on": True, "role": "middle", "span": 730}, "cuts": {"wing": [175], "wing2": [190], "wing3": [180]}}),
    "canard": mg(T, {"wing": {"x": 470, "sweep": 60, "z": 5}, "wing2": {"on": True, "role": "canard", "x": 60, "z": 15}, "tail": {"type": "none", "fins": 1},
        "vtail": {"x": 620, "z": 25}, "cuts": {"wing2": []}}),
    "tandem": mg(T, {"wing": {"x": 90, "span": 800}, "wing2": {"on": True, "role": "tandem", "x": 520, "z": 28}, "tail": {"type": "none"},
        "cuts": {"wing": [200], "wing2": [200]}}),
    "delta": mg(T, {"wing": {"shape": "delta", "span": 700, "root_chord": 420, "tip_chord": 60, "sweep": 330, "x": 200, "z": -10, "dihedral": 0, "twist": 0,
        "airfoil": "naca:0009", "tip": "raked", "controls": [{"id": "e", "type": "elevon", "start": 0.2, "end": 0.9, "hinge": 0.8}]},
        "tail": {"type": "none"}, "vtail": {"x": 560, "z": 30}, "fuselage": {"tail_h": 70, "tail_w": 50}, "cuts": {"wing": [120, 230]}}),
    "delta_2derivas": mg(T, {"wing": {"shape": "delta", "span": 700, "root_chord": 420, "tip_chord": 90, "sweep": 300, "x": 200, "z": -10, "dihedral": 0,
        "twist": 0, "airfoil": "naca:0009", "controls": [{"id": "e", "type": "elevon", "start": 0.55, "end": 0.95, "hinge": 0.82}]},
        "tail": {"type": "none", "fins": 2, "fin_y": 150, "cant": 12}, "vtail": {"x": 400, "z": -8, "height": 110, "root_chord": 130, "sweep": 60}, "fuselage": {"tail_h": 70, "tail_w": 50},
        "cuts": {"wing": [105, 230]}}),
    # --- colas
    "cola_t": mg(T, FAST, {"tail": {"type": "t"}, "htail": {"x": 672, "root_chord": 95, "tip_chord": 65}, "vtail": {"tip_chord": 95, "height": 160}}),
    "cola_cruz": mg(T, FAST, {"tail": {"type": "cruciform"}, "htail": {"x": 655, "root_chord": 90, "tip_chord": 60}, "vtail": {"tip_chord": 80, "height": 180}}),
    "cola_v": mg(T, FAST, {"tail": {"type": "v", "vangle": 36}, "htail": {"span": 440, "z": 22}}),
    "cola_v_hueca": mg(T, FAST, {"tail": {"type": "v", "vangle": 42}, "htail": {"span": 480, "z": 22, "structure": {"mode": "shell"}, "spars": [{"pos": 0.3, "d": 4}],
        "elevator": {"servo": {"on": True, "size": "5g"}}}, "cuts": {"htail": [120]}, "print": {"joint": "pins"}}),
    "cola_v_inv": mg(T, FAST, {"tail": {"type": "inv_v", "vangle": 35}, "htail": {"span": 440, "z": 120}}),
    "dobles_sobre_estab": mg(T, FAST, {"tail": {"type": "twin", "fin_y": 110, "cant": 8}, "vtail": {"x": 648, "z": 10, "height": 120, "root_chord": 95}}),
    "dobles_fuselaje": mg(T, FAST, {"tail": {"type": "twin", "fin_y": 12, "cant": 20}, "vtail": {"x": 600, "z": 12, "height": 130}, "fuselage": {"tail_w": 40}}),
    "cola_h": mg(T, FAST, {"tail": {"type": "h", "ventral": 0.3}, "vtail": {"x": 648, "height": 130, "root_chord": 95, "tip_chord": 60}}),
    "cola_h_sin_ventral": mg(T, FAST, {"tail": {"type": "h"}, "htail": {"dihedral": 4, "structure": {"mode": "shell"}}, "vtail": {"x": 640, "height": 110, "root_chord": 100}}),
    "dobles_ventral": mg(T, FAST, {"tail": {"type": "twin", "fin_y": 120, "ventral": 0.4}, "vtail": {"x": 640, "z": 10, "height": 150, "root_chord": 115}}),
}


# --- aviones completos con aircraft_body (sólo con «body»)
BODY = {
    "c_biplano": json.loads("""{"wing": {"span": 900, "root_chord": 170, "tip_chord": 160, "x": 170, "z": -28, "dihedral": 2, "tip": "round", "airfoil": "clarky-il", "ailerons": {"on": true, "start": 0.5, "end": 0.92}}, "wing2": {"on": true, "role": "upper", "span": 960, "root_chord": 170, "tip_chord": 160, "x": 130, "z": 125, "dihedral": 1, "tip": "round"}, "struts": {"on": true, "kind": "N", "y": [0.65], "cabane": true}, "fuselage": {"kind": "barnstormer", "length": 720, "width": 72, "height": 84}, "htail": {"x": 610, "z": 10, "tip": "round"}, "vtail": {"x": 605, "z": 18}, "gear": {"kind": "taildragger"}, "engines": {"layout": "nose"}, "cuts": {"wing": [150, 300], "wing2": [160, 320], "fuselage": [180, 360, 540]}, "mass": {"target_g": 1400}}"""),
    "c_bimotor": json.loads("""{"wing": {"span": 1100, "root_chord": 190, "tip_chord": 120, "x": 190, "z": -20, "airfoil": "clarky-il", "tip": "round"}, "tail": {"type": "twin", "fin_y": 130, "cant": 0}, "engines": {"layout": "twin", "y": [0.32]}, "fuselage": {"kind": "airliner", "length": 820, "width": 76, "height": 80}, "htail": {"x": 700, "z": 14, "span": 360}, "vtail": {"x": 700, "z": 14, "height": 110, "root_chord": 95}, "gear": {"kind": "tricycle"}, "cuts": {"wing": [183, 366], "fuselage": [200, 400, 600]}, "mass": {"target_g": 1700}}"""),
    "c_velero_v": json.loads("""{"wing": {"span": 1500, "root_chord": 180, "tip_chord": 110, "shape": "panels", "dihedral": 2, "panels": [{"y": 420, "chord": 160, "x": 4, "dihedral": 8}], "x": 150, "z": 26, "airfoil": "sd7037-il"}, "tail": {"type": "v", "vangle": 36}, "engines": {"layout": "none"}, "fuselage": {"kind": "pod_boom", "length": 420, "width": 56, "height": 64}, "htail": {"x": 830, "z": 6, "span": 400, "root_chord": 90, "tip_chord": 65}, "cuts": {"wing": [210, 585], "fuselage": [210]}, "mass": {"target_g": 700}}"""),
    "c_delta_edf": json.loads("""{"wing": {"shape": "delta", "span": 700, "root_chord": 420, "tip_chord": 60, "sweep": 330, "x": 260, "z": -10, "dihedral": 0, "twist": 0, "airfoil": "naca:0009", "controls": [{"id": "e", "type": "elevon", "start": 0.2, "end": 0.9, "hinge": 0.8}]}, "tail": {"type": "none"}, "vtail": {"x": 600, "z": 30}, "fuselage": {"kind": "jet", "length": 780, "width": 90, "height": 90}, "engines": {"layout": "edf"}, "cuts": {"wing": [120, 230], "fuselage": [190, 380, 570]}, "mass": {"target_g": 1300}}"""),
}
if "body" in sys.argv:
    CASES.update(BODY)


def weld(V, T_):
    q = np.round(V, 3)
    u, inv = np.unique(q, axis=0, return_inverse=True)
    F = inv.ravel()[T_]
    return u, F[(F[:, 0] != F[:, 1]) & (F[:, 1] != F[:, 2]) & (F[:, 0] != F[:, 2])]


def open_edges(V, T_):
    _, F = weld(V, T_)
    e = np.vstack([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
    n = int(max(e.max() + 1, 1))
    a = e[:, 0] * n + e[:, 1]
    b = e[:, 1] * n + e[:, 0]
    ua, ca = np.unique(a, return_counts=True)
    ub, cb = np.unique(b, return_counts=True)
    da, db = dict(zip(ua.tolist(), ca.tolist())), dict(zip(ub.tolist(), cb.tolist()))
    return sum(1 for k, v in da.items() if db.get(k, 0) != v)


def mesh_vol(V, T_):
    a, b, c = V[T_[:, 0]], V[T_[:, 1]], V[T_[:, 2]]
    return float(np.einsum("ij,ij->i", a, np.cross(b, c)).sum() / 6)


def bb(sh):
    b = sh.bounding_box()
    return np.array([[b.min.X, b.min.Y, b.min.Z], [b.max.X, b.max.Y, b.max.Z]])


class Mesh:
    """Punto dentro de una malla cerrada (paridad de cruces de un rayo oblicuo), vectorizado."""

    def __init__(self, V, F):
        d = np.array([1.0, 0.01234, 0.00711])
        self.d = d / np.linalg.norm(d)
        self.V0 = V[F[:, 0]]
        self.E1, self.E2 = V[F[:, 1]] - self.V0, V[F[:, 2]] - self.V0
        self.h = np.cross(self.d, self.E2)
        a = (self.E1 * self.h).sum(1)
        k = np.abs(a) > 1e-12
        self.V0, self.E1, self.E2, self.h, self.f = self.V0[k], self.E1[k], self.E2[k], self.h[k], 1.0 / a[k]

    def inside(self, P):
        out = np.zeros(len(P), bool)
        for i in range(0, len(P), 64):
            s = P[i:i + 64][:, None, :] - self.V0[None]
            u = self.f * (s * self.h).sum(2)
            q = np.cross(s, self.E1[None])
            v = self.f * (q * self.d).sum(2)
            t = self.f * (q * self.E2[None]).sum(2)
            out[i:i + 64] = ((u >= 0) & (v >= 0) & (u + v <= 1) & (t > 1e-9)).sum(1) % 2 == 1
        return out


def skin(r, lo, hi, n=4000):
    """Puntos repartidos por la piel de una pieza, 0.05 mm hacia dentro, dentro de la caja lo–hi."""
    V, F = r["_V"], r["_T"]
    A_, B_, C_ = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    k = np.all(np.maximum(np.maximum(A_, B_), C_) >= lo, 1) & np.all(np.minimum(np.minimum(A_, B_), C_) <= hi, 1)
    A_, B_, C_ = A_[k], B_[k], C_[k]
    if not len(A_):
        return np.zeros((0, 3))
    N_ = np.cross(B_ - A_, C_ - A_)
    ar = np.linalg.norm(N_, axis=1)
    ok_ = ar > 1e-6
    A_, B_, C_, N_, ar = A_[ok_], B_[ok_], C_[ok_], N_[ok_] / ar[ok_, None], ar[ok_]
    rng = np.random.default_rng(2)
    i = np.r_[np.arange(len(A_)), rng.choice(len(A_), n, p=ar / ar.sum())]
    u, v = rng.random(len(i)), rng.random(len(i))
    f = u + v > 1
    u[f], v[f] = 1 - u[f], 1 - v[f]
    P = A_[i] + u[:, None] * (B_ - A_)[i] + v[:, None] * (C_ - A_)[i] - 0.05 * N_[i]
    return P[np.all((P > lo) & (P < hi), 1)]


def check_overlaps(name, P, recs):
    """Solape de cada pareja (sólo si sus cajas se cruzan): booleana + confirmación por puntos con las mallas (OCC da fantasmas en caras
    que se tocan). Dos piezas izquierdas no se comparan: son el espejo de las derechas."""
    M = {}

    def mesh(k):
        if k not in M:
            M[k] = Mesh(recs[k]["_V"], recs[k]["_T"])
        return M[k]
    bbs = [bb(p["shape"]) for p in P]
    left = [bool(p.get("mirror_of")) for p in P]
    n, worst = 0, 0.0
    rng = np.random.default_rng(1)
    for i in range(len(P)):
        for j in range(i + 1, len(P)):
            if left[i] and left[j]:
                continue
            lo, hi = np.maximum(bbs[i][0], bbs[j][0]), np.minimum(bbs[i][1], bbs[j][1])
            if (hi - lo < 0.02).any():
                continue
            n += 1
            a, b = P[i], P[j]
            ia, ib = mesh(a["id"]), mesh(b["id"])
            Q = rng.uniform(lo, hi, (3000, 3))
            k = ia.inside(Q)
            est = (ib.inside(Q[k]).sum() if k.any() else 0) / len(Q) * float(np.prod(hi - lo))
            # puntos 0.05 mm por dentro de la piel de cada una: si ninguno cae en la otra, sólo se tocan (la booleana de OCC es lenta)
            if est == 0 and not (ib.inside(skin(recs[a["id"]], lo, hi)).any() or ia.inside(skin(recs[b["id"]], lo, hi)).any()):
                continue
            try:
                it = a["shape"] & b["shape"]
                sols = [s for s in it.solids() if s.volume > 0.3] if it is not None else []
            except Exception:
                sols = []
            for s in sols:                                        # ¿de verdad está dentro de las dos?
                V, F = B._tess(s, 0.05, 0.3)
                B_ = np.array([V.min(0), V.max(0)])
                R = rng.uniform(B_[0], B_[1], (2000, 3))
                R = R[Mesh(V, F).inside(R)][:200]
                if len(R):
                    est = max(est, s.volume * float((ia.inside(R) & ib.inside(R)).mean()))
            worst = max(worst, est)
            ok(est <= 1.0 + sum(1.05 * q["ties"]["mm3"] + 2 for q in (a, b) if q.get("ties")), f"{name}: {a['id']} y {b['id']} se solapan {est:.1f} mm³")
    return n, worst


def build(d):
    comps = A._components(d)
    P, W, I = [], [], {}
    for nm, c in comps:
        if "-v" in sys.argv:
            print("     ", nm, (c["info"] or {}).get("time_s"), "s", len(c["pieces"]), "piezas", flush=True)
        P += c["pieces"]
        W += c["warns"]
        I[nm] = c["info"]
    return P, W + A.v3_warnings(d), I


def geo(names):
    tot = []
    for name in names:
        t0, c0 = time.time(), time.process_time()
        d = A.normalize_design(CASES[name])
        ok(A.is_v3(d), f"{name}: no se reconoce como v3")
        try:
            P, W, I = build(d)
        except Exception:
            traceback.print_exc()
            ok(False, f"{name}: la construcción falló")
            continue
        t1 = time.time()
        ids = [p["id"] for p in P]
        ok(len(set(ids)) == len(ids), f"{name}: ids repetidos {ids}")
        nm = [p["name"] for p in P]
        ok(len(set(nm)) == len(nm), f"{name}: nombres repetidos {[x for x in nm if nm.count(x) > 1]}")
        recs, byid = {}, {}
        for p in P:
            r = B._record(p, d, (P[0].get("fx") if p["id"].endswith("_key") else None), None) if not p.get("mirror_of") else None
            if p["id"].endswith("_key"):
                fx = next(q["fx"] for q in P if q.get("group") == p["group"] and q.get("fx"))
                r = B._record(p, d, fx, None)
            if r is None:
                r = B._record(p, d, None, recs[p["mirror_of"]])
            recs[p["id"]] = r
            byid[p["id"]] = p
            V, F = r["_V"], r["_T"]
            ok(r["valid"], f"{name}/{p['id']}: sólido no válido")
            ok(r["nsolids"] == 1, f"{name}/{p['id']}: {r['nsolids']} sólidos")
            ok(r["volume"] > 50, f"{name}/{p['id']}: volumen {r['volume']:.1f}")
            oe = open_edges(V, F)
            ok(oe == 0, f"{name}/{p['id']}: malla abierta ({oe} aristas)")
            mv = mesh_vol(V, F)
            ok(abs(mv - r["volume"]) < 0.02 * r["volume"] + 5, f"{name}/{p['id']}: volumen de malla {mv:.0f} ≠ sólido {r['volume']:.0f}")
            ok(r["fits_bed"], f"{name}/{p['id']}: no cabe en la cama {r['print_size']}")
            ok(not r["feat_errors"], f"{name}/{p['id']}: error en features {r['feat_errors']}")
            if p.get("mirror_of"):                                # simetría
                q = recs[p["mirror_of"]]
                ok(np.allclose(q["_V"].min(0)[[0, 2]], V.min(0)[[0, 2]]) and abs(q["_V"][:, 1].min() + V[:, 1].max()) < 1e-6, f"{name}/{p['id']}: no es simétrica")
        n, worst = check_overlaps(name, P, recs)
        for k, i in I.items():
            for b in i.get("breaks", []):
                j = [round(c) for c in i["cuts"]].index(round(b))
                ok(i["cut_joints"][j] != "none", f"{name}: quiebro de {k} a {b} sin junta")
        dump = os.environ.get("V3_DUMP")                          # mallas de cada caso a una carpeta, para verlas
        if dump:
            json.dump({"pieces": [{"id": k, "group": r["group"], "mesh": json.loads(r["mesh_json"])} for k, r in recs.items()]},
                      open(os.path.join(dump, name + ".json"), "w"))
        ex = [e for nm_, c in A._components(d) for e in B._extras(d, c, next((p["fx"] for p in c["pieces"] if p.get("fx")), None))]
        m = sum(r["mass_g"] for r in recs.values())
        print(f"{name:26s} {len(P):3d} piezas {m:5.0f} g  parejas {n:3d} solape máx {worst:.2f} mm³  {t1 - t0:.0f}+{time.time() - t1:.0f} s (CPU {time.process_time() - c0:.0f})  extras {len(ex)}", flush=True)
        for w in W:
            print("      aviso:", w)
        tot.append((name, len(P), t1 - t0))
    return tot


def aero():
    """Contraste con integrales numéricas independientes."""
    def num(p, n=200000):
        nd = A.plan_nodes(p)
        Y = [q[0] for q in nd]
        y = (np.arange(n) + 0.5) / n * p["span"] / 2
        c, xo = np.interp(y, Y, [q[1] for q in nd]), np.interp(y, Y, [q[2] for q in nd])
        dy = p["span"] / 2 / n
        S = 2 * c.sum() * dy
        return S, 2 * (c * c).sum() * dy / S, p["x"] + 2 * (c * (xo + 0.25 * c)).sum() * dy / S
    from mech3d import aircraft_aero as AE
    for name, c in CASES.items():
        d = A.normalize_design(c)
        for k in ("wing", "wing2", "wing3", "htail"):
            if (d[k].get("on", k == "wing")):
                S, mac, x25 = num(d[k])
                q = AE.plan(d[k])
                ok(abs(q["S"] / S - 1) < 1e-6 and abs(q["mac"] / mac - 1) < 1e-6 and abs(q["x25"] - x25) < 1e-3, f"aero {name}/{k}: planta {q} ≠ {S, mac, x25}")
    # biplano a mano (alas rectas iguales 900×200 y 200 de cuerda, cola 360×100)
    base = {"wing": {"span": 900, "root_chord": 200, "tip_chord": 200, "sweep": 0, "x": 150, "z": -20, "twist": 0},
            "wing2": {"on": True, "role": "upper", "x": 110, "z": 160}, "htail": {"span": 360, "root_chord": 100, "tip_chord": 100, "sweep": 0, "x": 650}}
    d = A.normalize_design(base)
    st = A.flight_stats(d)
    S1 = 900 * 200
    ARb = (1.1 * 900) ** 2 / (2 * S1)
    a = 2 * math.pi * ARb / (2 + math.sqrt(4 + ARb ** 2))
    ARh = 3.6
    ah = 2 * math.pi * ARh / (2 + math.sqrt(4 + ARh ** 2))
    k = 1 - min(0.6, 2 * a / (math.pi * ARb))
    Sh = 36000
    np_ = (a * S1 * (150 + 50) + a * S1 * (110 + 50) + 0.9 * ah * Sh * k * (650 + 25)) / (2 * a * S1 + 0.9 * ah * Sh * k) - 0.03 * 200
    xle = (150 + 110) / 2
    cg = min(np_ - 0.12 * 200, xle + 0.35 * 200)
    ok(abs(st["np_x"] - np_) < 0.06 and abs(st["cg_x"] - cg) < 0.06, f"aero biplano: NP {st['np_x']} ≠ {np_:.2f}, CG {st['cg_x']} ≠ {cg:.2f}")
    ok(abs(st["s_total_dm2"] - 36) < 1e-6 and st["layout"] == "biplane", "aero biplano: superficie")
    print(f"biplano a mano: NP {np_:.1f} CG {cg:.1f} mm → servidor {st['np_x']} / {st['cg_x']}  margen {st['static_margin']}  Vh {st['vh']}")
    # canard
    d = A.normalize_design({"wing": {"span": 1000, "root_chord": 200, "tip_chord": 200, "x": 500, "z": 0}, "tail": {"type": "none"},
                            "wing2": {"on": True, "role": "canard", "span": 400, "root_chord": 100, "tip_chord": 100, "x": 60}})
    st = A.flight_stats(d)
    aw = 2 * math.pi * 5 / (2 + math.sqrt(29))
    ac_ = 2 * math.pi * 4 / (2 + math.sqrt(20))
    kw = 1 - 0.5 * min(0.6, 2 * ac_ / (math.pi * 4))
    np_ = (aw * 2e5 * kw * 550 + ac_ * 4e4 * 85) / (aw * 2e5 * kw + ac_ * 4e4) - 6
    ok(abs(st["np_x"] - np_) < 0.06 and abs(st["cg_x"] - (np_ - 36)) < 0.06, f"aero canard: NP {st['np_x']} ≠ {np_:.2f}")
    ok(abs(st["vc"] - 4e4 * (550 - 85) / (2e5 * 200)) < 1e-3, f"aero canard: vc {st['vc']}")
    print(f"canard a mano: NP {np_:.1f} CG {np_ - 36:.1f} → {st['np_x']} / {st['cg_x']}  vc {st['vc']}")
    # V: áreas efectivas
    d = A.normalize_design(CASES["cola_v"])
    st = A.flight_stats(d)
    S = 440 * (110 + 80) / 2 / 1e4
    ok(abs(st["htail_area_dm2"] - S * math.cos(math.radians(36)) ** 2) < 0.01 and abs(st["vtail_area_dm2"] - S * math.sin(math.radians(36)) ** 2) < 0.01, "aero V: áreas")
    for n, c in CASES.items():
        st = A.flight_stats(A.normalize_design(c))
        ok(st["cg_min"] < st["cg_x"] <= st["cg_max"] + 1e-6 and st["cg_x"] < st["np_x"], f"aero {n}: rango de CG raro {st['cg_min'], st['cg_x'], st['cg_max'], st['np_x']}")
        print(f"   {n:26s} {st['layout']:13s} CG {st['cg_x']:6.1f} [{st['cg_min']:.0f}–{st['cg_max']:.0f}] NP {st['np_x']:6.1f} SM {st['static_margin']:.3f} Vh {st['vh']} Vv {st['vv']}")


def compat():
    for d in ({}, T, {"type": "flying_wing"}, {"wing": {"shape": "trap", "tip": "square", "panels": []}, "tail": {"type": "conventional"}},
              {"wing2": {"on": False}, "wing3": None}):
        n = A.normalize_design(d)
        ok(not A.is_v3(n), f"compat: {d} activa v3")
        ok(A.normalize_design(n) == n or n.get("type") == "flying_wing", f"compat: normalizar dos veces cambia {d}")
    for name, c in CASES.items():
        n = A.normalize_design(c)
        ok(A.normalize_design(json.loads(json.dumps(n))) == n, f"{name}: normalizar dos veces cambia el diseño")


def zips(names=("biplano", "cola_v")):
    for n in names:
        d = A.normalize_design(CASES[n])
        r = json.loads(B.build_json(d))
        z = zipfile.ZipFile(io.BytesIO(B.export_zip(d, "stl")))
        st = [x for x in z.namelist() if x.endswith(".stl")]
        ok(len(st) == len(r["pieces"]), f"{n}: {len(st)} STL para {len(r['pieces'])} piezas")
        txt = z.read("LEEME.txt").decode()
        for w in ("PIEZAS", "LARGUEROS", "CENTRO DE GRAVEDAD", "ORDEN DE PEGADO"):
            ok(w in txt, f"{n}: LEEME sin {w}")
        print(f"zip {n}: {len(st)} STL, LEEME {len(txt)} letras, build {r['time_s']} s")


def api(port):
    def call(path, body=None):
        q = urllib.request.Request(f"http://127.0.0.1:{port}/api/plane{path}", data=json.dumps(body).encode() if body is not None else None,
                                   headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(q, timeout=300) as f:
            return f.read()
    c = json.loads(call("/catalog"))
    for k in ("fuselages", "tails", "engines", "gears", "wing_shapes", "canopies", "types"):
        ok(k in c, f"catalog sin {k}")
    ok(len(c["tails"]) >= 8 and len(c["wing_shapes"]) >= 4, "catalog: faltan colas o formas de ala")
    for n in ("cola_t", "canard", "delta_2derivas"):
        st = json.loads(call("/stats", CASES[n]))
        ok(st["layout"] in ("conventional", "canard", "tailless"), f"api {n}: layout {st['layout']}")
        t = time.time()
        r = json.loads(call("/build", CASES[n]))
        ok(all(p["fits_bed"] for p in r["pieces"]), f"api {n}: piezas que no caben")
        z = zipfile.ZipFile(io.BytesIO(call("/export", {"design": CASES[n], "format": "stl"})))
        ok(sum(x.endswith(".stl") for x in z.namelist()) == len(r["pieces"]), f"api {n}: export")
        print(f"api {n}: {len(r['pieces'])} piezas, {time.time() - t:.1f} s, avisos {r['warnings']}")


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "body"]
    names = [a for a in args if a in CASES]
    t = time.time()
    if "compat" in args or not args:
        compat()
    if "aero" in args or not args:
        aero()
    if "geo" in args or names or not args:
        geo(names or list(CASES))
    if "zip" in args:
        zips()
    if "api" in args:
        api(int(args[args.index("api") + 1]))
    print(f"\n{N[0]} comprobaciones, {len(FAILS)} fallos, {time.time() - t:.0f} s")
    for f in FAILS:
        print("  -", f)
    sys.stdout.flush()
    B._shutdown()
    os._exit(1 if FAILS else 0)
