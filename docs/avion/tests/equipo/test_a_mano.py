"""La cuenta hecha a mano, con lo que de verdad sale de la impresora: volumen y centro de cada malla terminada, varillas y alambres de la lista, motor donde queda y servos donde se dibujan. Contra lo que dice la balanza con la batería en cuatro sitios.
Sólo se toman de la página los gramos del equipo y dónde supone el variador, el receptor y los cables (nadie lo sabe hasta armarlo).
    … test_a_mano.py http://127.0.0.1:PUERTO/workshop [tipo,tipo…]      (sin tipos, 14; el servidor hace las piezas: 1 a 2 min por avión)"""
import json, os, subprocess, sys, time, urllib.request
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, "../../../..")); sys.path.insert(0, os.path.dirname(HERE))
from ui_cdp import Page

U = sys.argv[1]; IDS = (sys.argv[2] if len(sys.argv) > 2 else "trainer,biplane,glider,sailplane_v,warbird,jet_edf,canard,tandem,twin_boom,delta_prop,fw_zagi,twin,airliner,amphibian").split(",")
D = {o["id"]: o["d"] for o in json.loads(subprocess.run(["node", os.path.join(HERE, "disenos.mjs"), ROOT, "def"], capture_output=True, text=True, check=True).stdout)}
medio = lambda e: (min(e["mesh"]["v"][::3]) + max(e["mesh"]["v"][::3])) / 2
tubo = lambda D_, l: l * (0.001 * D_ * D_ if D_ <= 4 else .00155 * np.pi / 4 * (D_ * D_ - (D_ - 2) ** 2))
LISTO = "window.plane.equipo && window.plane.equipo.state().estado"
bad = 0


def malla(m):
    V, T = np.array(m["v"], float).reshape(-1, 3), np.array(m["i"]).reshape(-1, 3); a, b, c = V[T[:, 0]], V[T[:, 1]], V[T[:, 2]]
    v = (a * np.cross(b, c)).sum(1) / 6; return abs(v.sum()), ((v[:, None] * (a + b + c) / 4).sum(0) / v.sum())[0], np.linalg.norm(np.cross(b - a, c - a), axis=1).sum() / 2


p = Page(U, 1280, 800, ui="simple")
try:
    p.wait(LISTO, 60)
    for i in IDS:
        d = dict(D[i], build={"method": "print3d"}); r = urllib.request.Request(U.rsplit("/workshop", 1)[0] + "/api/plane/build", json.dumps(D[i]).encode(), {"Content-Type": "application/json"}); b = json.load(urllib.request.urlopen(r, timeout=900))
        p.js(f"window.plane.load({json.dumps(d)}); 1"); p.settle(700); p.wait(LISTO, 60); time.sleep(.8)
        q = p.js("""const P = window.plane, E = P.equipo, s = E.state(), B = P.balance(), T = s.tramos, o = [];
          for (const x of [T[0][0], s.best, (T[0][0] + T[T.length - 1][1]) / 2, T[T.length - 1][1]]) { E.mueve(x, false, 'bat', true); const z = E.state(); o.push([z.x, z.cg, z.lvl]); }
          return { o, E: B.E, min: B.cgMin, max: B.cgMax, lead: Math.max(B.ballast, B.aft), leadX: B.leadX, sv: E.servos().map((q) => [q.x, q.id, q.tipo, q.m]), kit: E.partes(), mac: P.stats().MAC }""")
        E, fw, L, mot, rho = q["E"], d.get("type") == "flying_wing", [], [], {"pla": 1.24, "lwpla": .8, "petg": 1.27}[(d.get("print") or {}).get("material") or "pla"] / 1000
        for w in b["pieces"]:
            v, x, ar = malla(w["mesh"]); hueca = abs(w["mass_g"] - rho * w["volume"]) < .02 * w["mass_g"] + .06; L.append((rho * (v if hueca else min(v, .8 * ar) + .15 * max(0, v - .8 * ar)), x))
        for e in b["extras"]:
            k, l, D_ = e["kind"], float(e.get("length") or 0), float(e.get("d") or 2)
            if k in ("rod", "joiner", "tube"): L.append((tubo(D_, l), medio(e)))
            elif k in ("wire", "axle", "pin"): L.append((l * .0062 * D_ * D_, medio(e)))
            elif k in ("motor", "edf"): mot.append(medio(e))
            elif k == "prop": L.append((E.get("prop_g") or 0, medio(e)))
        if fw: mot = mot or [q["kit"]["motor"][0][1]]
        if not mot and q["kit"].get("motor"): mot = [-5.0]; L.append((E.get("prop_g") or 0, -23))
        L += [(d["mass"]["motor_g"] if fw else E["motor_g"], x) for x in mot] + [tuple(x) for k in ("variador", "receptor", "cables") for x in q["kit"].get(k, [])]
        for x, ctl, t, m in q["sv"]:
            sf = d[ctl.split(".")[0]]; xc, g = sf["x"] + .72 * sf["root_chord"] + .3 * float(sf.get("sweep") or 0), E.get("servo_g") or d["mass"]["servo_g"] + 2; l = abs(xc - x); L += [(min(7, g) if t == "5g" else g, x), (1.3, xc)]
            if m == "f": L.append((l * 4.9e-3 + 2 if l > 200 else l * .014, (x + xc) / 2))
        if q["lead"] > .5: L.append((q["lead"], q["leadX"]))
        M, S = sum(g for g, _ in L), sum(g * x for g, x in L); G = E["batt"]["g"]; dif = [(S + G * x) / (M + G) - cg for x, cg, _ in q["o"]]; peor = max(dif, key=abs)
        falso = [round((S + G * x) / (M + G) - q["max"], 1) for x, _, l in q["o"] if l == "ok" and (S + G * x) / (M + G) > q["max"] + .015 * q["mac"]]
        mal = abs(peor) > .03 * q["mac"] or falso; bad += bool(mal); print("MAL " if mal else "bien", f"{i:12} mi CG menos el de la página, mm: " + " ".join(f"{x:+.1f}" for x in dif) + f"  ({peor / q['mac'] * 100:+.1f} % de la cuerda)", f"dice bien y queda {falso} mm detrás de la zona" if falso else "", flush=True)
finally:
    p.close()
print(len(IDS), "aviones,", bad, "fallos"); sys.exit(bool(bad))
