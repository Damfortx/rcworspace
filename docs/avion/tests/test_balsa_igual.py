"""BALSA: los aviones que ya salían siguen saliendo IGUAL, byte a byte: planchas, armado, láser, DXF aparte, plano y plantillas.
    .venv/bin/python docs/avion/tests/test_balsa_igual.py [trainer…] [--sin-pdf]        compara con docs/avion/tests/balsa/igual.json
    … --raiz <carpeta del proyecto> --apunta                                           (re)hace la referencia con el código de esa carpeta
Los 9 tipos × mínimo, normal y máximo × mm y pulgadas, y además tres con cama pequeña (K40) o cúter, que son los que parten piezas."""
import glob
import hashlib
import io
import json
import os
import re
import sys
import time
import zipfile

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
A = sys.argv[1:]
ROOT = os.path.abspath(A.pop(A.index("--raiz") + 1)) if "--raiz" in A else os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, ROOT)
from mech3d import balsa, balsa_fold, balsa_laser, balsa_pdf  # noqa: E402

REF = os.path.join(HERE, "balsa", "igual.json")
NINE = ("trainer", "trainer_low", "sport", "stol", "glider", "motoglider", "bush", "biplane", "bipe_aero")
want = [a for a in A if not a.startswith("--") and a != ROOT] or list(NINE)
sha = lambda b: hashlib.sha1(b if isinstance(b, bytes) else b.encode()).hexdigest()[:16]


def files(z):
    with zipfile.ZipFile(io.BytesIO(z)) as f:
        return sha(b"".join(n.encode() + f.read(n) for n in sorted(f.namelist())))


def pdf(b):
    return sha(re.sub(rb"/(CreationDate|ModDate|ID|Producer)[^\n]*|<[0-9a-f]{32}>", b"", b))


def one(raw):
    pl, m = balsa.full(raw)
    if not pl["support"]["ok"]:
        return {"no": pl["support"]["why"]}
    o = {"plans": sha(json.dumps({k: v for k, v in pl.items() if k != "hash"}, ensure_ascii=False)), "fold": sha(json.dumps({k: v for k, v in balsa_fold.fold(pl, m, raw).items() if k != "hash"}, ensure_ascii=False))}
    o["laser"] = files(balsa_laser.zip_svg(pl))
    if "--sin-pdf" not in A:
        o["plano"] = pdf(balsa_pdf.pdf(pl, m, "plan", "A4"))
    return o


def cases():
    for t in want:
        D = json.load(open(f"{HERE}/designs/{t}.json", encoding="utf-8"))["designs"]
        for z in ("min", "def", "max"):
            for q in ({}, {"units": "in"}):
                yield f"{t} {z} {q.get('units', 'mm')}", dict(D[z], balsa=q)
        if t in ("trainer", "bush", "biplane"):
            yield f"{t} k40", dict(D["def"], balsa={"machine": "k40"})
            yield f"{t} cúter", dict(D["def"], balsa={"cut": "knife"})


t0, got = time.time(), {}
for k, raw in cases():
    got[k] = one(raw)
if "--apunta" in A:
    json.dump(got, open(REF, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    print(f"apuntado: {len(got)} casos con el código de {ROOT} ({time.time() - t0:.0f} s)")
    sys.exit()
ref = json.load(open(REF, encoding="utf-8"))
more = [k for k in got if "no" in ref.get(k, {}) and "no" not in got[k]]      # tamaños que antes no salían y ahora sí (con carbono y tubos): no hay con qué comparar
got = {k: v for k, v in got.items() if "no" not in ref.get(k, {})}
bad = [f"{k}: cambia {[q for q in got[k] if got[k][q] != ref.get(k, {}).get(q)]}" for k in got if any(got[k][q] != ref.get(k, {}).get(q) for q in got[k])]
print("\n".join(bad) or f"IGUALES: {len(got)} casos ({time.time() - t0:.0f} s). Antes no salían y ahora sí: {', '.join(more) or 'ninguno'}")
sys.exit(bool(bad))
