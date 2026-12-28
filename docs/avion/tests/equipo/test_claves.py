"""Mover la batería no cambia ningún archivo ya hecho; correr los servos, sólo los que dicen dónde va la batería. La clave de la página (ready.js) y la del servidor (precompute.py), iguales.
    .venv/bin/python docs/avion/tests/equipo/test_claves.py      (sin servidor ni navegador)"""
import copy
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "../../../.."))
sys.path[:0] = [ROOT, os.path.join(ROOT, "deploy")]
import precompute as pre  # noqa: E402

L = [o for o in json.loads(subprocess.run(["node", os.path.join(HERE, "disenos.mjs"), ROOT, "def"], capture_output=True, text=True, check=True).stdout) if o["id"] in ("trainer", "biplane", "fw_zagi", "jet_edf")]
P, R, bad = pre.P, [], 0
for o in L:
    for path in ("/build", "/export", "/foam", "/foam/pdf", "/foam/guide", "/foam/fold", "/foam/trace", "/balsa", "/balsa/pdf", "/radio/auto"):
        for caso, lab in (("fábrica", None), ("batería", {"battery": {"x": 123.4}, "de": "x"}), ("servos", {"servos": {"x": 300.5}, "de": "x"})):
            d = copy.deepcopy(o["d"])
            if lab:
                d["balanceLab"] = lab
            R.append({"id": o["id"], "path": P + path, "caso": caso, "body": {"design": d} if path == "/export" else d})
with tempfile.TemporaryDirectory() as t:
    with open(os.path.join(ROOT, "app/static/plane/ready.js"), encoding="utf-8") as f, open(t + "/ready.mjs", "w", encoding="utf-8") as g:
        g.write(f.read())
    with open(t + "/x.mjs", "w", encoding="utf-8") as g:
        g.write("globalThis.window = {}; const { keyOf } = await import('./ready.mjs'); import { readFileSync } from 'node:fs'; const o = []; for (const r of JSON.parse(readFileSync(0))) o.push(await keyOf(r.path, {}, 'es', r.body)); console.log(JSON.stringify(o));")
    J = json.loads(subprocess.run(["node", t + "/x.mjs"], input=json.dumps(R), capture_output=True, text=True, check=True).stdout)
K = {}
for r, j in zip(R, J):
    k = pre.key_of(r["path"], {}, "es", r["body"])
    if k != j:
        bad += 1
        print("MAL  clave distinta en la página y en el servidor:", r["id"], r["path"], r["caso"])
    K[r["id"], r["path"], r["caso"]] = k
for (i, p, c), k in K.items():
    dice = p.split(P)[1] in ("/export", "/foam", "/foam/pdf", "/foam/guide", "/foam/fold", "/foam/trace")
    if c != "fábrica" and (k == K[i, p, "fábrica"]) != (c == "batería" or not dice):
        bad += 1
        print("MAL ", i, p, c, "cambia la clave" if c == "batería" or not dice else "no cambia la clave")
print(len(R), "claves,", bad, "fallos")
sys.exit(bool(bad))
