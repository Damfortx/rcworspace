"""Pruebas v2 del servidor del Taller de aviones RC: construcción en paralelo, features, info por pieza, print_matrix (postura de
impresión), extras (tubos de carbono, pasadores), costillas a mano (rib_stations), peso y tiempo del entrenador, exportación y API.

Uso (desde la raíz del proyecto):  .venv/bin/python test_v2.py [geo] [solapes] [api] [variante ...]
  geo      → construye las variantes con aircraft_build (6 procesos) y comprueba la respuesta de /build y el ZIP.
  solapes  → construye el entrenador en este proceso (misma geometría) y busca solapes entre piezas y espigas mal puestas
             (reutiliza las funciones de test_server.py; tarda ~2 min).
  api      → prueba la API en la instancia de prueba (puerto 8031, con MECH3D_PLANE_WORKERS=6).
"""
import io, json, math, os, struct, sys, time, traceback, urllib.error, urllib.request, zipfile

os.environ.setdefault("MECH3D_PLANE_WORKERS", "6")
import os as _os; sys.path.insert(0, _os.path.abspath(_os.path.join(_os.path.dirname(__file__), '../../..')))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from mech3d import aircraft as A
from mech3d import aircraft_build as B

FAILS, LOG = [], []
TRAINER = {"name": "Entrenador ala alta", "cuts": {"wing": [167, 333], "htail": [], "vtail": [], "fuselage": [190, 380, 570]}}
RIBS = [40, 100, 220, 260, 300, 420, 470]


def ok(cond, msg):
    if not cond:
        FAILS.append(msg)
        print("   FALLO:", msg, flush=True)
    return cond


def merged(*ds):
    out = {}
    for d in ds:
        out = A._merge(out, d) if out else json.loads(json.dumps(d))
    return out


VARIANTS = {
    "entrenador": TRAINER,
    "por_defecto": {},
    "pasadores": merged(TRAINER, {"print": {"joint": "pins"}}),
    "sin_junta": merged(TRAINER, {"print": {"joint": "none"}}),
    "ala_maciza": merged(TRAINER, {"wing": {"structure": {"mode": "solid"}}}),
    "costillas_a_mano": merged(TRAINER, {"wing": {"structure": {"rib_stations": RIBS}},
                                         "htail": {"structure": {"mode": "shell", "rib_stations": [60, 120]}},
                                         "vtail": {"structure": {"mode": "shell", "rib_stations": [50, 100]}}}),
    "sin_fuselaje": merged(TRAINER, {"fuselage": {"on": False}}),
    "cama_pequena": merged(TRAINER, {"print": {"bed": [185, 185, 200]}, "cuts": {"wing": [150, 300]}}),
    "cama_pequena_recta": merged(TRAINER, {"print": {"bed": [185, 185, 200], "fit_diagonal": False}, "cuts": {"wing": [150, 300]}}),
    "ala_volante": {"type": "flying_wing"},
}


def arr(mesh):
    return np.asarray(mesh["v"], float).reshape(-1, 3), np.asarray(mesh["i"], int).reshape(-1, 3)


def check_matrix(p, bed, name):
    M = np.asarray(p["print_matrix"], float).reshape(4, 4).T
    R, t = M[:3, :3], M[:3, 3]
    ok(np.abs(R @ R.T - np.eye(3)).max() < 1e-4 and abs(np.linalg.det(R) - 1) < 1e-4, f"{name}/{p['id']}: print_matrix no es un giro")
    ok(np.allclose(M[3], [0, 0, 0, 1]), f"{name}/{p['id']}: print_matrix con última fila rara")
    V, _ = arr(p["mesh"])
    W = V @ R.T + t
    lo, hi = W.min(0), W.max(0)
    ok(abs(lo[2]) < 0.05, f"{name}/{p['id']}: en la cama no apoya en Z=0 (zmin={lo[2]:.3f})")
    ok(abs(lo[0] + hi[0]) < 0.1 and abs(lo[1] + hi[1]) < 0.1, f"{name}/{p['id']}: no está centrada en la cama")
    size = hi - lo
    ok(np.abs(size - np.asarray(p["print_size"])).max() < 0.25, f"{name}/{p['id']}: print_size {p['print_size']} ≠ caja impresa {np.round(size, 1)}")
    if p["fits_bed"]:
        ok(hi[0] <= bed[0] / 2 + 0.06 and hi[1] <= bed[1] / 2 + 0.06 and hi[2] <= bed[2] + 0.06,
           f"{name}/{p['id']}: dice que cabe pero se sale de la cama ({np.round(size, 1)})")
    return size


def check_response(name, d, r):
    bed = d["print"]["bed"]
    ids = {p["id"]: p for p in r["pieces"]}
    names = {p["name"] for p in r["pieces"]}
    ok(len(ids) == len(r["pieces"]), f"{name}: ids repetidos")
    shell = d["wing"]["structure"]["mode"] == "shell"
    jt = d["print"]["joint"]
    fw = d.get("type") == "flying_wing"
    for p in r["pieces"]:
        pid = p["id"]
        for k in ("id", "name", "group", "mesh", "bbox", "volume", "mass_g", "print_size", "fits_bed", "warn", "features", "info",
                  "print_matrix", "centroid", "explode"):
            ok(k in p, f"{name}/{pid}: falta el campo {k}")
        V, T = arr(p["mesh"])
        ok(len(T) > 10 and T.max() < len(V), f"{name}/{pid}: malla incoherente")
        ok(not any("defecto" in w or "trozos" in w for w in p["warn"]), f"{name}/{pid}: {p['warn']}")
        ok(p["volume"] > 1 and p["mass_g"] > 0, f"{name}/{pid}: volumen/peso nulos")
        info = p["info"]
        for k in ("dims", "print_size", "volume", "mass_g", "material", "wall", "ribs", "rib_stations", "spars", "joints",
                  "orientation", "print_min", "notes"):
            ok(k in info, f"{name}/{pid}: info sin {k}")
        ok(info["print_min"] > 0 and isinstance(info["orientation"], str) and info["orientation"], f"{name}/{pid}: info incompleta")
        for j in info["joints"]:
            ok(j["with"] in names, f"{name}/{pid}: junta con «{j['with']}» que no es ninguna pieza")
            ok(j["kind"] in ("espiga (macho)", "hueco (hembra)", "pasadores", "a tope", "bisagra"), f"{name}/{pid}: tipo de junta raro {j['kind']}")
        size = check_matrix(p, bed, name)
        lo, hi = np.asarray(p["bbox"][0]), np.asarray(p["bbox"][1])
        ok(np.abs(V.min(0) - lo).max() < 0.02 and np.abs(V.max(0) - hi).max() < 0.02, f"{name}/{pid}: bbox no coincide con la malla")
        ok(np.abs((hi - lo) - np.asarray(info["dims"])).max() < 0.15, f"{name}/{pid}: info.dims distinto de la caja")
        # features: dentro de la caja de su pieza (2.5 mm de margen: los huecos «fantasma» empiezan 1.5 mm antes del corte)
        kinds = {}
        for f in p["features"]:
            ok(f["kind"] in ("rib", "spar", "joint", "socket", "hole", "firewall", "hinge"), f"{name}/{pid}: feature rara {f['kind']}")
            FV, FT = arr(f["mesh"])
            ok(len(FT) and FT.max() < len(FV), f"{name}/{pid}: malla de feature {f['kind']} incoherente")
            if len(FV):
                ok((FV.min(0) >= lo - 2.5).all() and (FV.max(0) <= hi + 2.5).all(),
                   f"{name}/{pid}: feature {f['kind']} fuera de la pieza ({np.round(FV.min(0), 1)}–{np.round(FV.max(0), 1)} vs {lo}–{hi})")
            kinds[f["kind"]] = kinds.get(f["kind"], 0) + 1
        g = p["group"]
        if g == "wing" and not pid.endswith("_key"):
            if shell:
                ok(kinds.get("rib", 0) >= 1 and kinds.get("spar", 0) >= 1, f"{name}/{pid}: faltan costillas/largueros en las features {kinds}")
                ok(info["wall"] == d["wing"]["structure"]["wall"], f"{name}/{pid}: info.wall")
            if d["wing"]["spars"]:
                ok(kinds.get("hole", 0) >= 1, f"{name}/{pid}: falta el agujero del larguero en las features")
                ok(len(info["spars"]) >= 1 and info["spars"][0]["length"] > 10, f"{name}/{pid}: info.spars {info['spars']}")
            if jt == "tenon" and info["joints"]:
                ks = [j["kind"] for j in info["joints"]]
                if "espiga (macho)" in ks:
                    ok(kinds.get("joint", 0) >= 1, f"{name}/{pid}: espiga sin feature «joint»")
                if "hueco (hembra)" in ks:
                    ok(kinds.get("socket", 0) >= 1, f"{name}/{pid}: hueco sin feature «socket»")
            if jt == "pins" and not fw:
                ok(kinds.get("hole", 0) >= 2, f"{name}/{pid}: faltan agujeros de pasador en las features")
        if pid.endswith("_key"):
            ok(kinds.get("joint", 0) == 1, f"{name}/{pid}: la llave debe verse como junta")
        if g == "fuselage" and p["info"]["joints"] and jt == "tenon":
            ok(kinds.get("joint", 0) + kinds.get("socket", 0) >= 1, f"{name}/{pid}: fuselaje sin features de junta")
        if pid == "fus_1" and d["fuselage"]["firewall"]["on"]:
            ok(kinds.get("firewall", 0) == 1, f"{name}/{pid}: falta el cortafuegos")
        if g in ("aileron", "elevator", "rudder", "elevon"):
            ok(kinds.get("hinge", 0) >= 1, f"{name}/{pid}: mando sin bisagra")
        # espejo: la izquierda mide lo mismo que la derecha
        if "_L" in pid and pid.replace("_L", "_R") in ids:
            q = ids[pid.replace("_L", "_R")]
            ok(abs(p["mass_g"] - q["mass_g"]) < 0.05 and np.allclose(p["print_size"], q["print_size"]), f"{name}/{pid}: no es igual que su pareja derecha")
            ok(abs(p["centroid"][1] + q["centroid"][1]) < 0.05, f"{name}/{pid}: el centroide no es simétrico")
    # rib_stations respetadas
    rs = d["wing"]["structure"].get("rib_stations")
    if shell and rs is not None:
        got = sorted(r_ for p in r["pieces"] if p["id"].startswith("wing_R") for r_ in p["info"]["rib_stations"])
        print(f"   costillas pedidas {rs} → puestas {got}", flush=True)
        ok(set(got) <= set(rs), f"{name}: costillas que no se pidieron {sorted(set(got) - set(rs))}")
        cuts = d["cuts"]["wing"]
        Lt = d["print"]["tenon_len"]
        need = [s for s in rs if all(abs(s - c) > Lt + 6 for c in cuts) and Lt + 6 < s < d["wing"]["span"] / 2 - 4]
        ok(set(need) <= set(got), f"{name}: faltan costillas pedidas {sorted(set(need) - set(got))}")
        ats = sorted(f.get("at") for p in r["pieces"] if p["id"].startswith("wing_R") for f in p["features"] if f["kind"] == "rib" and not f.get("bulkhead"))
        ok(sorted(got) == ats, f"{name}: las features «rib» no están en las estaciones ({ats})")
        for k in ("htail", "vtail"):
            want = d[k]["structure"].get("rib_stations")
            if d[k]["on"] and d[k]["structure"]["mode"] == "shell" and want:
                gk = sorted(r_ for p in r["pieces"] if p["group"] == k and "_L" not in p["id"] and not p["id"].endswith("_key") for r_ in p["info"]["rib_stations"])
                ok(gk == sorted(want), f"{name}: costillas de {k}: pedidas {want}, puestas {gk}")
    # extras: tubos de carbono con el largo del larguero − 2 mm; pasadores de 2 × largo de junta
    ex = r["extras"]
    for e in ex:
        EV, ET = arr(e["mesh"])
        ok(len(ET) and ET.max() < len(EV), f"{name}: malla del extra {e['name']} incoherente")
        if len(EV):
            span = float(np.sqrt(((EV[:, None, :] - EV[None, :, :]) ** 2).sum(2)).max()) if len(EV) < 200 else None
            if span is not None:
                ok(abs(span - math.hypot(e["length"], e["d"])) < 0.6, f"{name}: el extra {e['name']} mide {span:.1f} en su malla")
    if not fw:
        for k, lst in (r["stats"].get("spars") or {}).items():
            for sp in lst:
                rods = [e for e in ex if e["kind"] == "rod" and e["group"] == k and abs(e["d"] - sp["d"]) < 1e-6]
                want = 1 if k == "vtail" else 2
                ok(len(rods) == want, f"{name}: {len(rods)} tubos de carbono para {k}, se esperaban {want}")
                for e in rods:
                    ok(abs(e["length"] - (sp["length"] - 2)) < 0.3, f"{name}: tubo {e['name']} mide {e['length']}, larguero {sp['length']:.1f}")
    pins = [e for e in ex if e["kind"] == "pin"]
    if jt == "pins" and not fw:
        ok(len(pins) >= 4, f"{name}: sólo {len(pins)} pasadores en los extras")
    for e in pins:
        ok(abs(e["length"] - 2 * d["print"]["tenon_len"]) < 0.2 and abs(e["d"] - d["print"]["pin_d"]) < 1e-6, f"{name}: pasador {e['name']}")
    if fw:
        ok(any(e["kind"] == "rod" for e in ex), f"{name}: ala volante sin tubos de carbono")
        if d["wing"].get("joiner", {}).get("on"):
            ok(any(e["kind"] == "joiner" for e in ex), f"{name}: ala volante sin tubo de unión central")
    return ids


def stl_box(data):
    n = struct.unpack("<I", data[80:84])[0]
    a = np.frombuffer(data[84:84 + n * 50], dtype=np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]))
    V = a["v"].reshape(-1, 3)
    return n, V.min(0), V.max(0)


def check_zip(name, d, r, data, fmt="stl"):
    z = zipfile.ZipFile(io.BytesIO(data))
    nm = z.namelist()
    stls = sorted(n for n in nm if n.endswith(".stl"))
    steps = [n for n in nm if n.endswith(".step")]
    ok("LEEME.txt" in nm and "diseno.json" in nm, f"{name}: ZIP sin LEEME.txt / diseno.json")
    if fmt in ("stl", "both"):
        ok(len(stls) == len(r["pieces"]), f"{name}: ZIP con {len(stls)} STL para {len(r['pieces'])} piezas")
    if fmt in ("step", "both"):
        ok(len(steps) == len(r["pieces"]), f"{name}: ZIP con {len(steps)} STEP para {len(r['pieces'])} piezas")
    bed = d["print"]["bed"]
    for i, (fname, p) in enumerate(zip(stls, r["pieces"])):
        k, lo, hi = stl_box(z.read(fname))
        size = hi - lo
        ok(k > 10, f"{name}: {fname} vacío")
        ok(abs(lo[2]) < 0.1, f"{name}: {fname} no apoya en la cama (zmin {lo[2]:.2f})")
        ok(abs(lo[0] + hi[0]) < 0.3 and abs(lo[1] + hi[1]) < 0.3, f"{name}: {fname} no está centrado")
        ok(np.abs(size - np.asarray(p["print_size"])).max() < 0.4, f"{name}: {fname} mide {np.round(size, 1)}, /build decía {p['print_size']}")
        if p["fits_bed"]:
            ok(hi[0] <= bed[0] / 2 + 0.1 and hi[1] <= bed[1] / 2 + 0.1 and hi[2] <= bed[2] + 0.1, f"{name}: {fname} se sale de la cama")
    txt = z.read("LEEME.txt").decode("utf-8")
    for kw in ("PIEZAS", "LARGUEROS", "CENTRO DE GRAVEDAD"):
        ok(kw in txt, f"{name}: LEEME sin {kw}")
    return txt


def geo(names):
    B.warm(background=False)
    for name in names:
        over = VARIANTS[name]
        print(f"\n== {name}: {json.dumps(over)[:160]}", flush=True)
        try:
            d = A.normalize_design(over)
            t0 = time.time()
            txt = B.build_json(d)
            dt = time.time() - t0
            r = json.loads(txt)
        except Exception:
            traceback.print_exc()
            ok(False, f"{name}: la construcción falló")
            continue
        load = os.getloadavg()[0]
        st = r["stats"]
        print(f"   {len(r['pieces'])} piezas en {dt:.1f} s ({r['jobs']} trabajos, {r['workers']} procesos, carga de la máquina {load:.1f}); "
              f"{len(txt) // 1024} KB; peso {st['print_mass_g']} g; {st['pieces_too_big']} no caben; extras {st.get('extras')}", flush=True)
        print(f"   avisos: {r['warnings']}", flush=True)
        LOG.append((name, round(dt, 1), len(r["pieces"]), st["print_mass_g"]))
        check_response(name, d, r)
        nfeat = sum(len(p["features"]) for p in r["pieces"])
        print(f"   features: {nfeat}; tamaños: " + ", ".join(f"{p['id']}={p['print_size']}{'' if p['fits_bed'] else '✗'}" for p in r["pieces"]), flush=True)
        if name == "entrenador":
            ok(st["print_mass_g"] < 900, f"entrenador: pesa {st['print_mass_g']} g (objetivo < 900 g)")
            ok(st["pieces_too_big"] == 0, "entrenador: hay piezas que no caben en la cama")
            ok(dt < 12, f"entrenador: construcción {dt:.1f} s (objetivo < 12 s; carga {load:.1f}, {r['workers']} procesos)")
            t0 = time.time()
            B.build_json(A.normalize_design(merged(TRAINER, {"cuts": {"fuselage": [190, 380, 575]}})))
            dt2 = time.time() - t0
            print(f"   cambio sólo en los cortes del fuselaje: {dt2:.1f} s (se reutilizan ala y cola)", flush=True)
            ok(dt2 < dt, "la caché por parte no se usa")
            sample = next(p for p in r["pieces"] if p["id"] == "wing_R2")
            print("   ficha de wing_R2:", json.dumps(sample["info"], ensure_ascii=False), flush=True)
        if name in ("cama_pequena", "cama_pequena_recta"):
            print("   en diagonal:", [p["id"] for p in r["pieces"] if "diagonal" in p["info"]["orientation"]], flush=True)
            if name == "cama_pequena_recta":
                ok(not any("diagonal" in p["info"]["orientation"] for p in r["pieces"]), f"{name}: con fit_diagonal=false no debe girar en diagonal")
        if name == "cama_pequena":
            ok(any("diagonal" in p["info"]["orientation"] for p in r["pieces"]), f"{name}: ninguna pieza usa la colocación en diagonal")
        if name in ("entrenador", "pasadores", "sin_fuselaje", "ala_volante"):
            fmt = "both" if name == "sin_fuselaje" else "stl"
            t0 = time.time()
            try:
                data = B.export_zip(d, fmt)
                print(f"   exportar {fmt}: {len(data) // 1024} KB en {time.time() - t0:.1f} s", flush=True)
                txt = check_zip(name, d, r, data, fmt)
                if name == "entrenador":
                    print("   --- LEEME.txt (inicio) ---\n" + "\n".join("   | " + l for l in txt.splitlines()[:30]), flush=True)
            except Exception:
                traceback.print_exc()
                ok(False, f"{name}: la exportación falló")


def overlaps_check():
    """Misma geometría construida en este proceso: solapes entre piezas y espigas (funciones de test_server.py)."""
    import test_server as TS
    TS.VARIANTS["entrenador"] = TRAINER
    TS.BASE = "http://127.0.0.1:" + os.environ.get("MECH3D_TEST_PORT", "8031")
    TS.geo(["entrenador"])
    FAILS.extend(TS.FAILS)


BASE = "http://127.0.0.1:" + os.environ.get("MECH3D_TEST_PORT", "8031")


def http(method, path, body=None, timeout=240):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.headers, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers, e.read()


def api():
    import threading
    print("\n== API en", BASE, flush=True)
    s, h, b = http("GET", "/api/health")
    ok(s == 200, f"/api/health → {s}")
    s, h, b = http("GET", "/api/plane/airfoils")
    ok(s == 200 and len(json.loads(b)["items"]) > 100, "/airfoils")
    s, h, b = http("GET", "/api/plane/default")
    dd = json.loads(b)
    ok(dd["wing"]["structure"] == {"mode": "shell", "wall": 0.8, "rib_spacing": 70, "rib_t": 0.8, "rib_stations": None}
       and dd["print"]["fit_diagonal"] is True, f"/default sin los valores ligeros: {dd['wing']['structure']}")
    time.sleep(3)                                 # /airfoils arranca los procesos en segundo plano
    t0 = time.time()
    s, h, b = http("POST", "/api/plane/build", TRAINER)
    dt = time.time() - t0
    ok(s == 200, f"/build → {s} {b[:300]}")
    if s == 200:
        r = json.loads(b)
        print(f"   build entrenador: {len(r['pieces'])} piezas, {len(b) // 1024} KB, {dt:.1f} s (servidor {r['time_s']} s, {r['workers']} procesos)", flush=True)
        ok(dt < 12, f"/build del entrenador tardó {dt:.1f} s")
        check_response("api", A.normalize_design(TRAINER), r)
    other = merged(TRAINER, {"name": "otro", "wing": {"span": 900}})
    th = threading.Thread(target=lambda: http("POST", "/api/plane/build", other))
    th.start()
    time.sleep(1.0)
    t0 = time.time()
    s, h, b = http("GET", "/api/health", timeout=30)
    hdt = time.time() - t0
    s2, h2, b2 = http("GET", "/api/plane/airfoil/clarky-il", timeout=30)
    adt = time.time() - t0 - hdt
    print(f"   durante otra construcción: /api/health {hdt * 1000:.0f} ms, /airfoil {adt * 1000:.0f} ms", flush=True)
    ok(s == 200 and hdt < 1.0 and s2 == 200 and adt < 1.0, "el servidor se bloquea durante /build")
    th.join()
    t0 = time.time()
    s, h, b = http("POST", "/api/plane/build", TRAINER)
    print(f"   build repetido (caché): {time.time() - t0:.2f} s", flush=True)
    ok(s == 200 and time.time() - t0 < 1.5, "la caché de /build no funciona")
    s, h, b = http("POST", "/api/plane/build", {"wing": {"airfoil": "noexiste-xx"}})
    ok(s in (400, 404), f"perfil inexistente → {s}")
    s, h, b = http("POST", "/api/plane/build", [1, 2])
    ok(s in (400, 422), f"cuerpo no válido → {s}")
    t0 = time.time()
    s, h, b = http("POST", "/api/plane/export", {"design": TRAINER, "format": "stl"})
    ok(s == 200 and h.get("Content-Type", "").startswith("application/zip"), f"/export → {s} {b[:200]}")
    if s == 200:
        print(f"   export: {len(b) // 1024} KB en {time.time() - t0:.1f} s, {h.get('Content-Disposition')}", flush=True)
        s3, _, b3 = http("POST", "/api/plane/build", TRAINER)
        check_zip("api-export", A.normalize_design(TRAINER), json.loads(b3), b)
    s, h, b = http("POST", "/api/plane/export", {"design": {}, "format": "obj"})
    ok(s == 400, f"/export con formato raro → {s}")
    s, h, b = http("POST", "/api/plane/stats", {})
    ok(s == 200 and "cg_x" in json.loads(b), "/stats")
    s, h, b = http("GET", "/avion")
    ok(s == 200, f"/avion → {s}")
    s, h, b = http("GET", "/")
    ok(s == 200, "la página principal dejó de servirse")


if __name__ == "__main__":
    args = sys.argv[1:] or ["geo"]
    names = [a for a in args if a in VARIANTS] or list(VARIANTS)
    t0 = time.time()
    if "geo" in args:
        geo(names)
    if "solapes" in args:
        overlaps_check()
    if "api" in args:
        api()
    print(f"\nResumen: {LOG}  ({time.time() - t0:.0f} s)")
    print("FALLOS:" if FAILS else "TODO OK", *FAILS, sep="\n  ")
