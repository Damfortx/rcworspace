"""Pruebas del servidor del Taller de aviones RC.
Uso:  nice -n 15 .venv/bin/python test_server.py [geo] [api] [variante ...]
  geo → construye variantes del diseño y comprueba sólidos, solapes, espigas, pasadores y exportación.
  api → prueba la API en la instancia de prueba (puerto 8011).
"""
import io, json, struct, sys, time, traceback, urllib.error, urllib.request, zipfile
import os as _os; sys.path.insert(0, _os.path.abspath(_os.path.join(_os.path.dirname(__file__), '../../..')))
import numpy as np
from mech3d import aircraft as A
from build123d import GeomType

FAILS, LOG = [], []


def ok(cond, msg):
    if not cond:
        FAILS.append(msg)
        print("   FALLO:", msg, flush=True)
    return cond


VARIANTS = {
    "default": {},
    "sin_cortes": {"cuts": {"wing": [], "htail": [], "vtail": [], "fuselage": []}},
    "pasadores": {"print": {"joint": "pins"}},
    "sin_junta": {"print": {"joint": "none"}},
    "ala_maciza": {"wing": {"structure": {"mode": "solid"}}},
    "punta_distinta": {"wing": {"tip_airfoil": "naca:2412", "sweep": 40, "dihedral": 6}},
    "sin_fuselaje": {"fuselage": {"on": False}},
    "cortes_fus_cola": {"cuts": {"wing": [170, 340], "htail": [100], "vtail": [70], "fuselage": [250, 450, 600]},
                        "htail": {"structure": {"mode": "shell"}}, "vtail": {"structure": {"mode": "shell"}}},
}


def cyl_faces(shape, r):
    n = 0
    for f in shape.faces():
        try:
            if f.geom_type == GeomType.CYLINDER and abs(f.radius - r) < 1e-3:
                n += 1
        except Exception:
            pass
    return n


from OCP.BRepClass3d import BRepClass3d_SolidClassifier
from OCP.gp import gp_Pnt
from OCP.TopAbs import TopAbs_IN


_MESH = {}


def _mesh(shape):
    k = id(shape)
    if k not in _MESH:
        v, t = shape.tessellate(0.03, 0.15)
        V = np.array([(p.X, p.Y, p.Z) for p in v], float)
        T = np.array(t, int)
        V0 = V[T[:, 0]]
        E1, E2 = V[T[:, 1]] - V0, V[T[:, 2]] - V0
        d = np.array([1.0, 0.01234, 0.00711])
        d /= np.linalg.norm(d)
        h = np.cross(d, E2)
        a = (E1 * h).sum(1)
        ok_ = np.abs(a) > 1e-12
        _MESH[k] = (shape, V0[ok_], E1[ok_], E2[ok_], h[ok_], 1.0 / a[ok_], d, V.min(0), V.max(0))
    return _MESH[k]


def _inside_many(shape, P):
    """Punto dentro de la malla fina de la pieza (paridad de cruces de un rayo). P (n,3) → bool (n,)."""
    _, V0, E1, E2, h, f, d, lo, hi = _mesh(shape)
    P = np.asarray(P, float)
    res = np.zeros(len(P), bool)
    inb = np.all((P >= lo) & (P <= hi), axis=1)
    idx = np.where(inb)[0]
    for c0 in range(0, len(idx), 64):
        sel = idx[c0:c0 + 64]
        s = P[sel][:, None, :] - V0[None]
        u = f * (s * h).sum(2)
        q = np.cross(s, E1[None])
        v = f * (q * d).sum(2)
        t = f * (q * E2[None]).sum(2)
        hit = (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 1e-9)
        res[sel] = hit.sum(1) % 2 == 1
    return res


def verified(inter, a, b, n=60):
    """La booleana de OCC a veces devuelve intersecciones fantasma cerca de caras que se tocan: se comprueban puntos interiores
    de cada trozo de la intersección contra las dos piezas. Devuelve (volumen confirmado, volumen bruto)."""
    raw = inter.volume
    real = 0.0
    rng = np.random.default_rng(0)
    for s in inter.solids():
        if s.volume < 0.05:
            continue
        bb = s.bounding_box()
        P = rng.uniform([bb.min.X, bb.min.Y, bb.min.Z], [bb.max.X, bb.max.Y, bb.max.Z], (3000, 3))
        P = P[_inside_many(s, P)][:n]
        if not len(P):
            continue
        both = (_inside_many(a, P) & _inside_many(b, P)).sum()
        real += s.volume * both / len(P)
    return real, raw


def overlaps(pieces):
    out = []
    bbs = [p["shape"].bounding_box() for p in pieces]
    for i in range(len(pieces)):
        for j in range(i + 1, len(pieces)):
            A_, B_ = bbs[i], bbs[j]
            if (A_.max.X < B_.min.X or B_.max.X < A_.min.X or A_.max.Y < B_.min.Y or B_.max.Y < A_.min.Y
                    or A_.max.Z < B_.min.Z or B_.max.Z < A_.min.Z):
                continue
            a, b = pieces[i]["shape"], pieces[j]["shape"]
            try:
                inter = a & b
                v, raw = verified(inter, a, b) if inter.volume > 0.5 else (inter.volume, inter.volume)
                if raw > 0.5:
                    print(f"     {pieces[i]['id']} ∩ {pieces[j]['id']}: booleana {raw:.2f} mm³ → confirmado {v:.2f} mm³", flush=True)
            except Exception as e:
                v = -1
            # control independiente de la booleana: puntos al azar en la caja común, dentro de las dos piezas
            lo = np.maximum([A_.min.X, A_.min.Y, A_.min.Z], [B_.min.X, B_.min.Y, B_.min.Z])
            hi = np.minimum([A_.max.X, A_.max.Y, A_.max.Z], [B_.max.X, B_.max.Y, B_.max.Z])
            rng = np.random.default_rng(1)
            NS = 4000
            P = rng.uniform(lo, hi, (NS, 3))
            hits = int((_inside_many(a, P) & _inside_many(b, P)).sum())
            if hits:
                est = hits / NS * float(np.prod(hi - lo))
                print(f"     {pieces[i]['id']} ∩ {pieces[j]['id']}: {hits} puntos de muestra dentro de las dos (≈{est:.0f} mm³)", flush=True)
                v = max(v, est)
            out.append((pieces[i]["id"], pieces[j]["id"], v))
    return out


def stl_info(data):
    n = struct.unpack("<I", data[80:84])[0]
    arr = np.frombuffer(data[84:84 + n * 50], dtype=np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]))
    V = arr["v"].reshape(-1, 3)
    return n, V.min(0), V.max(0)


def check_export(d, fmt, pieces):
    t0 = time.time()
    data = A.export_zip(d, fmt)
    z = zipfile.ZipFile(io.BytesIO(data))
    names = z.namelist()
    stls = [n for n in names if n.endswith(".stl")]
    steps = [n for n in names if n.endswith(".step")]
    print(f"   export {fmt}: {len(data) // 1024} KB, {len(stls)} STL, {len(steps)} STEP, {time.time() - t0:.1f} s", flush=True)
    ok("LEEME.txt" in names, "falta LEEME.txt")
    if fmt in ("stl", "both"):
        ok(len(stls) == len(pieces), f"STL {len(stls)} != piezas {len(pieces)}")
        bed = d["print"]["bed"]
        for n in stls:
            k, lo, hi = stl_info(z.read(n))
            ok(k > 10, f"{n}: STL vacío")
            ok(abs(lo[2]) < 0.3, f"{n}: no apoya en la cama (zmin={lo[2]:.2f})")
            ok(abs(lo[0] + hi[0]) < 1 and abs(lo[1] + hi[1]) < 1, f"{n}: no está centrado")
    if fmt in ("step", "both"):
        ok(len(steps) == len(pieces), f"STEP {len(steps)} != piezas {len(pieces)}")
    txt = z.read("LEEME.txt").decode("utf-8")
    for kw in ("PIEZAS", "LARGUEROS", "CENTRO DE GRAVEDAD", "ORDEN DE PEGADO"):
        ok(kw in txt, f"LEEME sin sección {kw}")
    return txt


def geo(names):
    for name in names:
        over = VARIANTS[name]
        print(f"\n== Variante {name}: {json.dumps(over)}", flush=True)
        d = A.normalize_design(over)
        t0 = time.time()
        try:
            pieces, warns, info, dt = A.assemble(d)
        except Exception:
            traceback.print_exc()
            ok(False, f"{name}: la construcción falló")
            continue
        print(f"   construcción {dt:.1f} s, {len(pieces)} piezas; avisos: {warns}", flush=True)
        LOG.append((name, round(dt, 1), len(pieces)))
        ok(dt < 60, f"{name}: construcción lenta ({dt:.0f} s)")
        for p in pieces:
            ok(p["valid"], f"{name}/{p['id']}: sólido no válido")
            ok(p["volume"] > 1, f"{name}/{p['id']}: volumen {p['volume']}")
            ok(p["nsolids"] == 1, f"{name}/{p['id']}: {p['nsolids']} sólidos")
        ids = {p["id"]: p for p in pieces}
        # solapes por pares
        t1 = time.time()
        ov = overlaps(pieces)
        bad = [o for o in ov if o[2] > 1.0 or o[2] < 0]
        print(f"   solapes: {len(ov)} pares con cajas que se tocan, máx {max([o[2] for o in ov] or [0]):.3f} mm³ ({time.time() - t1:.1f} s)", flush=True)
        for a, b, v in bad:
            ok(False, f"{name}: {a} y {b} se solapan {v:.2f} mm³")
        pr = d["print"]
        Lt, clear = pr["tenon_len"], pr["clear"]
        # espigas del ala: existe, sale Lt del corte y queda dentro de la forma de la vecina sin tocarla
        cuts = d["cuts"]["wing"]
        st = [0.0] + cuts + [d["wing"]["span"] / 2]
        joints = info["wing"]["cut_joints"]
        surf = A.Surf("wing", d["wing"], A.get_airfoil(d["wing"]["airfoil"]), A.get_airfoil(d["wing"]["tip_airfoil"] or d["wing"]["airfoil"]))
        for j, yc in enumerate(cuts):
            pin_ = ids[f"wing_R{j + 1}"]
            nxt = ids[f"wing_R{j + 2}"]
            if joints[j] == "tenon":
                bb = pin_["shape"].bounding_box()
                ok(abs(bb.max.Y - (yc + Lt)) < 0.6, f"{name}: la espiga del corte {yc} no sale {Lt} mm (maxY={bb.max.Y:.1f})")
                ten = pin_["shape"] & A._box((-A.BIG, yc + 0.01, -A.BIG), (A.BIG, A.BIG, A.BIG))
                vt = ten.volume
                inside = (ten & surf.solid(yc, st[j + 2])).volume
                touch = (ten & nxt["shape"]).volume
                print(f"   espiga ala y={yc}: {vt:.0f} mm³, dentro de la vecina {inside / max(vt, 1e-9) * 100:.1f} %, toca {touch:.3f} mm³", flush=True)
                ok(vt > 100, f"{name}: espiga del corte {yc} inexistente")
                ok(inside > 0.995 * vt, f"{name}: la espiga del corte {yc} se sale de la pieza vecina")
                ok(touch < 0.5, f"{name}: la espiga del corte {yc} toca la vecina ({touch:.2f} mm³)")
            elif joints[j] == "pins":
                r = (pr["pin_d"] + clear) / 2
                ok(cyl_faces(pin_["shape"], r) >= 1 and cyl_faces(nxt["shape"], r) >= 1, f"{name}: faltan agujeros de pasador en el corte {yc}")
        if info["wing"]["root_joint"] == "tenon":
            ok("wing_key" in ids, f"{name}: falta la llave central del ala")
        if info["wing"]["root_joint"] == "pins":
            r = (pr["pin_d"] + clear) / 2
            ok(cyl_faces(ids["wing_R1"]["shape"], r) >= 2, f"{name}: faltan pasadores en la raíz")
        # larguero: agujero Ø d + clear en todas las piezas del ala
        for s in d["wing"]["spars"]:
            r = (s["d"] + clear) / 2
            for p in pieces:
                if p["group"] == "wing" and p["id"] != "wing_key":
                    ok(cyl_faces(p["shape"], r) >= 1, f"{name}/{p['id']}: sin agujero de larguero Ø{2 * r:.1f}")
        # manguito del fuselaje
        if d["fuselage"]["on"]:
            fj = info["fuselage"]["joints"]
            for i, xc in enumerate(d["cuts"]["fuselage"]):
                p = ids[f"fus_{i + 1}"]
                if fj[i] == "tenon":
                    bb = p["shape"].bounding_box()
                    ok(abs(bb.max.X - (xc + Lt)) < 0.6, f"{name}: el manguito del corte {xc} no sale {Lt} mm (maxX={bb.max.X:.1f})")
            ok("hatch" in ids, f"{name}: falta la tapa de batería")
        # cortes de cola: las piezas existen
        for k, n_ in (("htail", "htail_R"), ("vtail", "vtail_")):
            if d[k]["on"]:
                want = len(d["cuts"][k]) + 1
                got = len([p for p in pieces if p["id"].startswith(n_) and p["id"][len(n_):].isdigit()])
                ok(got == want, f"{name}: {k} tiene {got} piezas, se esperaban {want}")
        # respuesta de /build (formato)
        res = json.loads(A.build_json(d))
        for p in res["pieces"]:
            ok(set(["id", "name", "group", "mesh", "bbox", "volume", "mass_g", "print_size", "fits_bed", "warn"]) <= set(p), f"{name}: campos de pieza incompletos")
            ok(p["group"] in ("wing", "aileron", "htail", "elevator", "vtail", "rudder", "fuselage", "hatch"), f"{name}: grupo raro {p['group']}")
            ok(len(p["mesh"]["v"]) % 3 == 0 and max(p["mesh"]["i"]) < len(p["mesh"]["v"]) // 3, f"{name}/{p['id']}: malla incoherente")
        print("   tamaños:", [(p["id"], p["print_size"], p["fits_bed"]) for p in res["pieces"]], flush=True)
        if name in ("default", "sin_fuselaje", "pasadores"):
            txt = check_export(d, "both" if name == "sin_fuselaje" else "stl", pieces)
            if name == "default":
                print("   --- LEEME.txt ---\n" + "\n".join("   | " + l for l in txt.splitlines()), flush=True)


BASE = "http://127.0.0.1:" + __import__("os").environ.get("MECH3D_TEST_PORT", "8011")


def http(method, path, body=None, timeout=180):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.headers, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers, e.read()


def api():
    print("\n== API en", BASE, flush=True)
    s, h, b = http("GET", "/api/health")
    ok(s == 200, f"/api/health → {s}")
    t0 = time.time()
    s, h, b = http("GET", "/api/plane/airfoils")
    j = json.loads(b)
    print(f"   airfoils: {s}, {len(j['items'])} perfiles, {len(j['popular'])} recomendados, offline={j['offline']} ({time.time() - t0:.1f} s)", flush=True)
    ok(s == 200 and len(j["items"]) >= 1638 and len(j["popular"]) == 11, "lista de perfiles incompleta")
    ids = {i["id"] for i in j["items"]}
    for p in j["popular"]:
        ok(p["id"] in ids, f"recomendado {p['id']} no está en la lista")
    for aid, th in (("clarky-il", 11.7), ("naca:0009", 9.0), ("naca0012-il", 12.0), ("e387-il", 9.1)):
        s, h, b = http("GET", "/api/plane/airfoil/" + aid)
        ok(s == 200, f"/airfoil/{aid} → {s} {b[:200]}")
        if s == 200:
            j = json.loads(b)
            print(f"   airfoil {aid}: {j['name']}, {len(j['pts'])} pts, espesor {j['thickness']} % en {j['thickness_x']} %, combadura {j['camber']} %", flush=True)
            ok(abs(j["thickness"] - th) < 0.4, f"{aid}: espesor {j['thickness']} (esperado ≈{th})")
            ok(j["pts"][0] == j["pts"][-1] and j["pts"][0][0] == 1.0, f"{aid}: el borde de fuga no está cerrado")
    for bad in ("noexiste-xx", "..%2F..%2Fetc%2Fpasswd", "UPPER", "naca:12345"):
        s, h, b = http("GET", "/api/plane/airfoil/" + bad)
        print(f"   airfoil {bad}: {s} {b[:120]!r}", flush=True)
        ok(s == 404, f"/airfoil/{bad} debería ser 404 y fue {s}")
    t0 = time.time()
    s, h, b = http("POST", "/api/plane/build", {})
    dt = time.time() - t0
    ok(s == 200, f"/build → {s} {b[:300]}")
    if s == 200:
        j = json.loads(b)
        print(f"   build: {len(j['pieces'])} piezas, {len(b) // 1024} KB, {dt:.1f} s (servidor {j['time_s']} s); avisos {j['warnings']}", flush=True)
        ok(dt < 40, f"/build tardó {dt:.0f} s")
        ok(set(j["stats"]) >= {"wing_area_dm2", "aspect_ratio", "mac", "cg_x", "wing_loading", "vh", "vv", "print_mass_g"}, "stats incompletos")
    # el servidor sigue respondiendo mientras construye (no bloquea): se lanza otra construcción y se pide la salud a la vez
    import threading
    other = {"name": "otro", "wing": {"span": 900}}
    th = threading.Thread(target=lambda: http("POST", "/api/plane/build", other))
    th.start()
    time.sleep(1.0)
    t0 = time.time()
    s, h, b = http("GET", "/api/health", timeout=30)
    hdt = time.time() - t0
    s2, h2, b2 = http("GET", "/api/plane/airfoil/clarky-il", timeout=30)
    adt = time.time() - t0 - hdt
    print(f"   durante otra construcción: /api/health {hdt * 1000:.0f} ms, /airfoil {adt * 1000:.0f} ms", flush=True)
    ok(s == 200 and hdt < 2.0, "el servidor se bloquea durante /build")
    ok(s2 == 200 and adt < 2.0, "/airfoil espera a la construcción")
    th.join()
    t0 = time.time()
    s, h, b = http("POST", "/api/plane/build", {})
    print(f"   build repetido (caché): {time.time() - t0:.2f} s", flush=True)
    ok(time.time() - t0 < 3, "la caché de /build no funciona")
    s, h, b = http("POST", "/api/plane/build", {"wing": {"airfoil": "noexiste-xx"}})
    print(f"   build con perfil inexistente: {s} {b[:160]!r}", flush=True)
    ok(s in (400, 404), "perfil inexistente en /build debería dar 400/404")
    s, h, b = http("POST", "/api/plane/build", [1, 2])
    ok(s in (400, 422), f"cuerpo no válido → {s}")
    t0 = time.time()
    s, h, b = http("POST", "/api/plane/export", {"design": {}, "format": "stl"})
    ok(s == 200 and h.get("Content-Type", "").startswith("application/zip"), f"/export → {s}")
    if s == 200:
        z = zipfile.ZipFile(io.BytesIO(b))
        n = z.namelist()
        print(f"   export: {len(b) // 1024} KB, {len(n)} archivos, {time.time() - t0:.1f} s, disposición {h.get('Content-Disposition')}", flush=True)
        ok("LEEME.txt" in n and len([x for x in n if x.endswith('.stl')]) == 18, "ZIP de /export incompleto")
    s, h, b = http("POST", "/api/plane/export", {"design": {}, "format": "obj"})
    ok(s == 400, f"/export con formato raro → {s}")
    s, h, b = http("POST", "/api/plane/stats", {})
    ok(s == 200 and "cg_x" in json.loads(b), "/stats")
    s, h, b = http("GET", "/avion")
    print(f"   /avion: {s} cache-control={h.get('Cache-Control')}", flush=True)
    ok(s in (200, 404), "/avion")
    s, h, b = http("GET", "/")
    ok(s == 200, "la página principal dejó de servirse")


if __name__ == "__main__":
    args = sys.argv[1:] or ["geo", "api"]
    names = [a for a in args if a in VARIANTS] or list(VARIANTS)
    t0 = time.time()
    if "geo" in args:
        geo(names)
    if "api" in args:
        api()
    print(f"\nResumen: {LOG}  ({time.time() - t0:.0f} s)")
    print("FALLOS:" if FAILS else "TODO OK", *FAILS, sep="\n  ")
