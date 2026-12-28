"""La batería entra derecha por la tapa (o por la cabina que se quita): la abertura es más larga y más ancha que ella, en los aviones impresos.

    .venv/bin/python docs/avion/tests/test_tapa.py                       los 38 en tres tamaños, con las medidas de la abertura y sus labios (sin hacer piezas; 1 min)
    … test_tapa.py --solido biplane,fw_zagi:max,…                        además con las piezas de verdad: válidas, de una pieza, caben en la cama, plomo con su peso real,
                                                                         y una batería maciza que baja por la abertura sin tocar nada (1 a 5 min por avión)
Puede entrar de canto: es lo normal en los más pequeños (la salida dice «canto»). El largo y el ala encima los mira también test_proporciones.mjs."""
import json
import os
import subprocess
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.environ.get("RAIZ") or os.path.join(HERE, "../../.."))
sys.path.insert(0, ROOT)
from mech3d import aircraft as ac, aircraft_body as ab, aircraft_equilibrio as eq  # noqa: E402

HOLGURA, ANCHO = 8, 1                                           # mm de más: a lo largo, y a lo ancho entre labio y labio
JS = """const L=await import(process.argv[1]);const {diseno,bal,SZ}=L,q=JSON.parse(process.argv[2]),o=[];
for(const T of SZ.TYPES)for(const s of ['min','def','max'])if(!q.length||q.includes(T.id)||q.includes(T.id+':'+s)){const d=diseno(T.id,T.span[s]),B=bal(d);o.push({id:T.id,s,span:T.span[s],d,b:B.E.batt,x:B.xBest})}
process.stdout.write(JSON.stringify(o))"""
bad = n = 0


def chk(c, msg):
    global bad, n
    n += 1
    if not c:
        bad += 1
        print("MAL ", msg, flush=True)


def disenos(q):
    r = subprocess.run(["node", "--input-type=module", "-e", JS, os.path.join(HERE, "tengo/lib.mjs"), json.dumps(q)], env=dict(os.environ, RAIZ=ROOT), capture_output=True, text=True)
    return json.loads(r.stdout) if not r.returncode else sys.exit(r.stderr[-2000:])


def abertura(d):
    """(X de delante, X de atrás, Z del corte, 1 techo o −1 panza, ancho libre(X)) de la tapa de la batería; None si no lleva (cuerpo plano)."""
    F, f = ac.make_fus(d), d["fuselage"]
    wall, clear, c, h = f["wall"], d["print"]["clear"], f.get("canopy") or {}, f["hatch"]
    if getattr(F, "kind", "") == "profile":
        return None
    if not ac.is_v3(d):                                         # (como aircraft._fuselage_pieces)
        x0, x1 = h["x0"], h["x0"] + h["len"]
        z = f["height"] / 2 - 0.6 * min(F.ab(X)[1] for X in np.linspace(x0, x1, 13))
        return x0, x1, z, 1, lambda X: 2 * (eq._half(F, X, z + 4) - wall - clear - 1.6)
    if c.get("on") and c.get("hatch"):                          # (como aircraft_body._canopy_data)
        dome = ab.canopy_dome(d, F)
        z = dome.z_base_min() - 1.5
        return dome.x0, dome.x0 + dome.ln, z, 1, lambda X: 2 * F.half_w(X, z + 2.2, wall + clear + 1.6)
    if not h["on"]:
        return None
    x0, x1, s = h["x0"], h["x0"] + h["len"], 1 if h.get("side", "top") == "top" else -1      # (como aircraft_body._hatches)
    P = F.prof(np.linspace(x0, x1, 17))
    b = 0.6 * float(((P[:, 2] + P[:, 3]) / 2).min())
    z = float((P[:, 1] + P[:, 2]).min()) - b if s > 0 else float((P[:, 1] - P[:, 3]).max()) + b
    return x0, x1, z, s, lambda X: 2 * F.half_w(X, z + 4 * s, wall + clear + 1.6)


def hueco(A, b):
    """(ancho libre en el mejor tramo donde cabe el largo de la batería, X donde empieza ese tramo)"""
    x0, x1, _, _, w = A
    X = np.arange(x0 + 1, x1 - 0.99, 1.0)
    W, m = np.array([w(x) for x in X]), int(b["len"]) + 2
    return max(((float(W[i:i + m].min()), float(X[i])) for i in range(len(X) - m + 1)), default=(0.0, x0))


def choque(a, b):
    r = a & b
    return sum(q.volume for q in r.solids()) if r else 0.0


def solido(o, d):
    from build123d import Align, Box, Pos
    who, b = f"{o['id']} {o['span']}", o["b"]
    ps = ac.assemble(d)[0]
    for p in ps:
        chk(p["valid"], f"{who}: {p['id']} no es un sólido válido")
        chk(p["nsolids"] == 1, f"{who}: {p['id']} sale en {p['nsolids']} trozos")
        chk(ac._orient(p["verts"], p["bases"], d["print"]["bed"], p["fallback"])[2], f"{who}: {p['id']} no cabe en la cama")
    B = eq.equilibrio(d, o["d"], [(ac._mass(p, ac.DENSITY[d["print"]["material"]]), p["centroid"][0], p["group"]) for p in ps])
    t = f"{who}: {len(ps)} piezas, {B['mass_g']:.0f} g, plomo {B['ballast']:.1f} g delante y {B['aft']:.1f} g detrás"
    if o.get("A"):
        w, x = hueco(o["A"], b)
        _, _, z, s, _ = o["A"]
        an, al = (b["w"], b["h"]) if w >= b["w"] + ANCHO else (b["h"], b["w"])
        F, X, wall = ac.make_fus(d), np.linspace(x, x + b["len"] + 2, 9), d["fuselage"]["wall"]      # baja hasta quedar dentro, o hasta el fondo: ahí se tumba (en los pequeños el cuerpo no es más hondo). Los 3 mm: el manguito de una junta engorda la pared
        zb = next(v for v in z - s * np.arange(al + 2, 0, -0.5) if min(eq._half(F, q, v - s * (wall + 3)) for q in X) >= an / 2)
        lomo = min(F.zc(q) + s * (F.ab(q)[1] - wall) for q in X) if s > 0 else max(F.zc(q) - F.ab(q)[1] + wall for q in X)
        chk(s * (lomo - zb) >= al, f"{who}: con la tapa puesta, la batería ({al} mm de alto) no cabe debajo: hay {s * (lomo - zb):.0f}")
        caja = Pos(x, 0, zb) * Box(b["len"] + 2, an, 2 * al + 32, align=(Align.MIN, Align.CENTER, Align.MIN if s > 0 else Align.MAX))
        toca = {p["id"]: v for p in ps if p["group"] not in ("hatch", "canopy") for v in [choque(p["shape"], caja)] if v > 1}
        chk(not toca, f"{who}: la batería ({b['len']} × {an} × {al}) toca al entrar: {toca} mm³")
        t += f"; la batería baja por la abertura {'de canto' if an == b['h'] else 'plana'}"
    print("    ", t, flush=True)


if __name__ == "__main__":
    real = "--solido" in sys.argv
    J = disenos([q for a in sys.argv[1:] if a != "--solido" for q in a.split(",")])
    for o in J:
        d, b, who = ac.normalize_design(o["d"]), o["b"], f"{o['id']} {o['span']}"
        o["A"] = A = None if d.get("type") == "flying_wing" else abertura(d)
        if A:
            w, _ = hueco(A, b)
            chk(A[1] - A[0] >= b["len"] + HOLGURA, f"{who}: la abertura mide {A[1] - A[0]:.0f} mm y la batería {b['len']}")
            chk(w >= min(b["w"], b["h"]) + ANCHO, f"{who}: la abertura deja {w:.1f} mm de ancho y la batería mide {b['w']} × {b['h']}")
            if "--ver" in sys.argv or b["h"] + ANCHO <= w < b["w"] + ANCHO:
                print(f"     {who}: {A[1] - A[0]:.0f} × {w:.0f} mm libres, batería {b['len']} × {b['w']} × {b['h']}: {'plana' if w >= b['w'] + ANCHO else 'canto'}")
        if real:
            solido(o, d)
    print(f"{len(J)} aviones, {n} comprobaciones, {bad} fallos")
    sys.exit(bool(bad))
