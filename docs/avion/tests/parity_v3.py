"""Paridad v3 entre la página (geom.js / aero.js, con node) y el servidor: planta por nodos, puntos en el mundo y datos de vuelo.
Uso: .venv/bin/python docs/avion/tests/parity_v3.py   (tolerancia 0,05 mm; stats 0,2)"""
import json, os, re, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.argv = sys.argv[:1]
import test_v3_surf as T
from mech3d import aircraft as A
import numpy as np

SRC = os.path.join(A.ROOT, "app", "static", "plane")
JS = """
import * as G from './geom.js?v=3';
import fs from 'fs';
const D = JSON.parse(fs.readFileSync(process.argv[2])), out = {};
for (const [name, raw] of Object.entries(D)) {
  try {
    const d = G.fillDefaults(raw), o = { nodes: {}, pts: {} };
    for (const k of G.surfKinds(d)) {
      o.nodes[k] = G.nodesOf(d, k).map((n) => [n.y, n.c, n.xo, n.dih]);
      const S = G.surf(d, k);
      o.pts[k] = [0, .13, .37, .5, .81, .97, 1].flatMap((t) => [0, .25, .7, 1].map((f) => { const p = G.surfPoint(S, t, f, 0); return Array.isArray(p) ? p : [p.x, p.y, p.z]; }));
    }
    const s = G.stats(d);
    o.stats = Object.fromEntries(Object.entries(s).filter(([, v]) => typeof v !== 'function'));
    out[name] = o;
  } catch (e) { out[name] = { error: String(e.stack).slice(0, 400) }; }
}
fs.writeFileSync(process.argv[3], JSON.stringify(out));
"""

if __name__ == "__main__":
    cases = {k: A.normalize_design(v) for k, v in T.CASES.items()}
    cases["trainer"] = A.normalize_design(T.T)
    zagi = json.load(open(os.path.join(HERE, "designs", "fw_zagi.json"), encoding="utf-8"))["designs"]["def"]
    cases["ala volante con cola encendida"] = A.normalize_design(dict(zagi, htail=dict(zagi["htail"], on=True)))      # (la cola no cuenta; la velocidad mínima no se cae)
    with tempfile.TemporaryDirectory() as tmp:
        for f in os.listdir(SRC):
            if f.endswith(".js"):
                shutil.copy(os.path.join(SRC, f), tmp)
        if os.path.isdir(os.path.join(SRC, "data")):
            shutil.copytree(os.path.join(SRC, "data"), os.path.join(tmp, "data"))
        open(os.path.join(tmp, "package.json"), "w").write('{"type":"module"}')
        open(os.path.join(tmp, "run.js"), "w").write(JS)
        json.dump(cases, open(os.path.join(tmp, "in.json"), "w"))
        r = subprocess.run(["node", "run.js", "in.json", "out.json"], cwd=tmp, capture_output=True, text=True)
        if r.returncode:
            print(r.stderr[:2000])
            sys.exit(2)
        js = json.load(open(os.path.join(tmp, "out.json")))
    bad = n = 0
    for name, d in cases.items():
        o = js[name]
        if "error" in o:
            print(name, "ERROR JS", o["error"])
            bad += 1
            continue
        S = A.surfaces(d)
        if set(S) != set(o["pts"]):
            print(name, "superficies", list(S), list(o["pts"]))
            bad += 1
        worst = 0.0
        for k, s in S.items():
            if k not in o["pts"]:
                continue
            P = np.array([s.to_world(s.place(t, [[f * s.chord(t), 0.0]]))[0] for t in (0, .13, .37, .5, .81, .97, 1) for f in (0, .25, .7, 1)])
            q = np.array(o["pts"][k], float)
            e = float(np.abs(P - q).max())
            worst = max(worst, e)
            n += 1
            if e > 0.05:
                bad += 1
                i = int(np.abs(P - q).max(1).argmax())
                print(f"{name}/{k}: {e:.3f} mm  servidor {np.round(P[i], 2)} página {np.round(q[i], 2)}")
        st, sj = A.flight_stats(d), o["stats"]
        for a, b in (("cg_x", "cg_x"), ("np_x", "np_x"), ("mac_ref", "mac_ref"), ("s_total_dm2", "s_total_dm2"), ("static_margin", "static_margin"),
                     ("cg_min", "cg_min"), ("cg_max", "cg_max"), ("stall_kmh", "stall_kmh"), ("cubic_loading", "cubic_loading"), ("layout", "layout")):
            n += 1
            va, vb = st.get(a), sj.get(b)
            okk = va == vb if isinstance(va, str) else (vb is not None and abs(va - vb) <= (0.006 if a in ("static_margin", "s_total_dm2") else 0.11))
            if not okk:
                bad += 1
                print(f"{name}: {a} servidor {va} página {vb}")
        print(f"{name:26s} puntos máx {worst:.4f} mm")
    print(f"{n} comprobaciones, {bad} fallos")
    os._exit(1 if bad else 0)
