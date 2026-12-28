"""BALSA: que el armado, la compra y el plano digan lo que de verdad lleva cada avión (lo que tropieza a quien nunca ha construido uno).
    .venv/bin/python -B docs/avion/tests/test_balsa_textos.py [tipo…]        los 28 que no son de los de siempre, a tamaño normal (unos 3 minutos)
Ruedas compradas = paso que las pone · ala volante: elevones, sin cola ni bandeja, y las tuercas de las derivas antes de cerrar la punta · hacia dónde va cada mando, según la cola ·
centro de gravedad fuera del ala (tándem): se marca en el cuerpo · el plomo, también en el paso de equilibrar · nada de «0 × 0 mm» en el plano · nada suelto en el aire cuando el ala se aparta."""
import json
import os
import re
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.abspath(os.path.join(HERE, *[".."] * 3)), HERE]
from mech3d import balsa, balsa_fold, balsa_pdf  # noqa: E402

VIEJOS = ("trainer", "trainer_low", "sport", "stol", "glider", "motoglider", "bush", "biplane", "bipe_aero", "twin_body")
want = sys.argv[1:] or [f[:-5] for f in sorted(os.listdir(HERE + "/designs")) if f[:-5] not in VIEJOS]
n = 0
for t in want:
    raw = json.load(open(f"{HERE}/designs/{t}.json", encoding="utf-8"))["designs"]["def"]
    pl, m = balsa.full(raw)
    o, bad = balsa_fold.fold(pl, m, raw), []
    ok = lambda c, q: bad.append(q) if not c else None
    S, B, C = {s["key"]: s for s in o["steps"]}, " · ".join(q["text"] for q in pl["summary"]["buy"]), " ".join(pl["summary"]["steps"])
    all_ = " ".join(s["title"] + " " + s["text"] for s in o["steps"])
    k = m.info["kit"].t
    ok(("ruedas de" in B) == ("pon las ruedas" in S["gear"]["text"]), "ruedas: la compra y el paso no dicen lo mismo")
    ok(not (re.search(r"cuernos? de mando para la cola", B) and "cuernos y varillas de mando" in B), "los cuernos de la cola, dos veces en la compra")
    ok("mandos" in S and S["mandos"]["n"] == len(o["steps"]) - 1, "falta comprobar los mandos antes de equilibrar")
    if k["fw"]:
        ok("bandeja" not in C and "Cola: " not in C, "un ala volante no lleva bandeja ni cola")
        ok("tuercas de su deriva" in S["tips"]["text"] and "tuercas de su deriva" in C, "las tuercas de las derivas, antes de cerrar la punta")
    if k["tail"] == "none" and k["wings"] == 1:
        ok(not re.search("aler[oó]n", all_ + C + " ".join(p.name for p in m.parts), re.I), "aquí son elevones, no alerones")
    roles = [w["role"] for w in k["alas"]]
    ok(("cola en V" in S["mandos"]["text"]) == (k["tail"] in ("v", "inv_v")) and ("alita de delante bajan" in S["mandos"]["text"]) == ("canard" in roles), "hacia dónde van los mandos")
    x, ch = pl["summary"]["cg"]["from_le"], k["alas"][0]["chord"]
    ok(("Marca en el cuerpo" in S["balance"]["text"]) == (x > 0.95 * ch), f"el punto de equilibrio cae a {x} mm y el ala mide {ch:.0f}")
    ok((pl["summary"]["cg"].get("lead_g") or 0) <= 0.5 or "de plomo" in S["balance"]["text"], "el plomo no sale en el paso de equilibrar")
    lejos = {c for s in o["steps"] for v in s.get("moves") or [] for c in v["copies"]}
    paso = {c["id"]: c["step"] for p in o["parts"] for c in p["copies"]}
    alas = {paso[c] for c in lejos}
    for e in o["extras"]:                                        # lo que se pone en un paso del ala viaja con ella
        if e["step"] in alas and e["step"] not in {paso[c] for c in paso if c not in lejos and not re.search("cradle|gauge|le_gauge", c)}:
            ok(e.get("with"), f"{e['id']} se queda en el aire cuando el ala se aparta")
    with tempfile.NamedTemporaryFile(suffix=".pdf") as f:
        f.write(balsa_pdf.pdf(pl, m, "plan", "A4"))
        f.flush()
        try:
            txt = subprocess.run(["pdftotext", "-layout", f.name, "-"], capture_output=True, text=True, check=True).stdout
            ok(not re.search(r"\b0 × 0 mm|· 0 mm", txt), "«0 × 0 mm» en el plano")
        except FileNotFoundError:
            print("  (sin pdftotext: no se lee el plano)")
    n += bool(bad)
    print("MAL " if bad else "bien", t, flush=True)
    for q in bad:
        print("     ✗", q, flush=True)
print("TODO BIEN" if not n else f"{n} MAL", f"de {len(want)}")
sys.exit(bool(n))
