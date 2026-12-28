"""La tabla de «Lo que ya tengo» (app/static/plane/tengo_data.js y tengo_sil.js) y la de los aviones con cambios (tengo_recetas.js).
    python docs/avion/tests/tengo/tabla.py            las rehace enteras (la de los cambios son unos 1.100 planos: con 8 procesos, media hora)
    python docs/avion/tests/tengo/tabla.py --cambios  sólo la de los cambios (variantes.mjs)
    python docs/avion/tests/tengo/tabla.py --vieja    ¿sigue valiendo?  0 = sí · 1 = hay que rehacerla
Hay que mirarlo cuando cambien los cálculos del taller (sizing*.js, equilibrio.js, bodygeo.js…), los tipos de avión o los planos (mech3d/foam*.py, balsa*.py).
Lo intermedio queda en build/tengo y sirve para seguir si se corta; --nuevo lo tira antes de empezar. PROCESOS=2 por defecto."""
import glob
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time

H = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get("RAIZ") or os.path.abspath(os.path.join(H, "../../../.."))
OUT = os.environ.get("TENGO_OUT") or os.path.join(ROOT, "build", "tengo")
HUELLA, N = os.path.join(H, "tabla.json"), int(os.environ.get("PROCESOS", "2"))
PAGINA = ["sizing", "sizing3", "geom", "bodygeo", "aero", "airfoil", "tailless", "equilibrio", "equipo_servos", "tengo_mio", "tengo_receta"]
ENV = dict(os.environ, OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", PYTHONDONTWRITEBYTECODE="1", RAIZ=ROOT, TENGO_OUT=OUT)


MIRA = ("trainer|foamboard", "fw_zagi|foamboard", "biplane|foamboard", "jet_edf|foamboard", "trainer|balsa", "biplane|balsa")      # los planos que se repiten para saber si la tabla sigue valiendo


def planos_de_muestra():
    """Lo que pesaban, al hacer la tabla, los aviones de MIRA a su tamaño normal."""
    T = {t["id"]: t["span"]["def"] for t in json.load(open(os.path.join(ROOT, "app/static/plane/data/types.json"), encoding="utf-8"))["types"]}
    D = {q: {k: v for f in glob.glob(os.path.join(OUT, q + "_[0-9]*.json")) for k, v in json.load(open(f, encoding="utf-8")).items()} for q in ("foam", "balsa")}
    o = {}
    for k in MIRA:
        t, m = k.split("|")
        v = D["foam" if m == "foamboard" else "balsa"].get(f"{t}|{T.get(t)}") or {}
        g = sum(q["m"] for q in v["items"]) if "items" in v else v.get("dry")
        if g:
            o[k] = round(g, 1)
    return o


def huellas():
    F = [f"app/static/plane/{f}.js" for f in PAGINA] + ["app/static/plane/data/types.json", "app/static/plane/data/balsa.json", "app/static/plane/data/equipo.json"]
    F += ["docs/avion/tests/tengo/variantes.mjs"] + [f"docs/avion/home/{f}" for f in ("S.json", "P.json", "draw.js")]
    F += sorted(os.path.relpath(p, ROOT) for k in ("aircraft*", "foam*", "balsa*") for p in glob.glob(os.path.join(ROOT, "mech3d", k + ".py")) if "laser" not in p)
    return {f: hashlib.sha1(open(os.path.join(ROOT, f), "rb").read()).hexdigest()[:12] for f in F if os.path.exists(os.path.join(ROOT, f))}


def a_la_vez(ordenes):
    P = [subprocess.Popen(["nice", "-n", "15", *o], env=ENV, stderr=subprocess.PIPE, text=True) for o in ordenes]
    for p in P:
        e = p.communicate()[1]
        if p.returncode:
            sys.exit(f"falló: {' '.join(p.args)}\n{e[-2000:]}")


def cambios():
    t0, g = time.time(), os.path.join(H, "gen_variantes.mjs")
    for f in glob.glob(os.path.join(OUT, "v*_*.json")) + glob.glob(os.path.join(OUT, "cuatro_*.json")):
        os.remove(f)
    a_la_vez([["node", g, "taller", str(i), str(N)] for i in range(N)])
    a_la_vez([["node", g, "cuatro", str(i), str(N)] for i in range(N)])
    for q in ("vfoam", "vbalsa"):
        a_la_vez([[sys.executable, os.path.join(H, "gen_planos.py"), q, str(i), str(N), "1e9"] for i in range(N)])
    a_la_vez([["node", g, "plomo", str(i), str(N)] for i in range(N)])
    a_la_vez([["node", os.path.join(H, "gen_recetas.mjs")]])
    print("los aviones con cambios", round(time.time() - t0), "s", flush=True)


def rehace(nuevo):
    if nuevo:
        shutil.rmtree(OUT, ignore_errors=True)
    antes, t0 = huellas(), time.time()
    marca = os.path.join(OUT, "huellas.json")
    if os.path.exists(marca) and json.load(open(marca, encoding="utf-8")) != antes:
        print("lo intermedio era de otra versión: se empieza de cero")
        shutil.rmtree(OUT)
    os.makedirs(OUT, exist_ok=True)
    json.dump(antes, open(marca, "w", encoding="utf-8"))
    if len(glob.glob(os.path.join(OUT, "taller_*.json"))) < N:
        a_la_vez([["node", os.path.join(H, "gen_taller.mjs"), str(i), str(N)] for i in range(N)])
    print("1 de 3 · el taller", round(time.time() - t0), "s", flush=True)
    for q in ("foam", "balsa"):
        a_la_vez([[sys.executable, os.path.join(H, "gen_planos.py"), q, str(i), str(N), "1e9"] for i in range(N)])
    print("2 de 3 · los planos", round(time.time() - t0), "s", flush=True)
    a_la_vez([["node", os.path.join(H, "gen_tabla.mjs"), "plomo", str(i), str(N)] for i in range(N)])
    a_la_vez([["node", os.path.join(H, "gen_tabla.mjs")]])
    cambios()
    if huellas() != antes:
        sys.exit("los cálculos han cambiado mientras se hacía: hay que repetirla")
    json.dump({"archivos": antes, "planos": planos_de_muestra()}, open(HUELLA, "w", encoding="utf-8"), indent=0)
    print("3 de 3 · hecha en", round(time.time() - t0), "s")
    return 0


def vieja():
    v = json.load(open(HUELLA, encoding="utf-8")) if os.path.exists(HUELLA) else {}
    era, v, a = v.get("planos", {}), v.get("archivos", {}), huellas()
    C = sorted(k for k in {*a, *v} if a.get(k) != v.get(k))
    if not C:
        print("la tabla está al día")
        return 0
    print("han cambiado:", ", ".join(C))
    X = json.loads(subprocess.run(["node", os.path.join(H, "muestra.mjs")], env=ENV, capture_output=True, text=True, check=True).stdout)
    if any(not f.startswith("docs/avion/home") for f in C):      # unos cuantos planos de verdad
        sys.path.insert(0, H)
        import gen_planos as gp
        D = json.load(open(os.path.join(OUT, "muestra.json"), encoding="utf-8"))
        for k, g0 in era.items():
            if k in D:
                d, m = D[k], k.split("|")[1]
                g = gp.balsa_mass(d).get("structure_g", 0) if m == "balsa" else sum(q["m"] for q in gp.foam(d)["items"])
                X.append([k.split("|")[0], "peso en " + m, g0, g])
    mal = [x for x in X if not x[3] or abs(x[2] / x[3] - 1) > 0.025]
    for t, q, tabla, hoy in mal[:20]:
        print(f"  {t}: {q}, la tabla dice {tabla:.1f} y hoy sale {hoy or float('nan'):.1f}")
    sil = [f for f in C if f.startswith("docs/avion/home")]
    if mal or sil:
        print("VIEJA: hay que rehacerla (python docs/avion/tests/tengo/tabla.py)" + (" · también las siluetas" if sil else ""))
        return 1
    print(f"sigue valiendo: {len(X)} cifras comparadas y ninguna se mueve")
    return 0


if __name__ == "__main__":
    A = sys.argv[1:]
    if set(A) - {"--vieja", "--nuevo", "--cambios"}:
        sys.exit(__doc__)
    if "--cambios" in A:
        os.makedirs(OUT, exist_ok=True)
        sys.exit(cambios())
    sys.exit(vieja() if "--vieja" in A else rehace("--nuevo" in A))
