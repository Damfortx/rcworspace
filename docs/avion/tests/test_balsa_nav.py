"""BALSA sin build123d, OCP, scipy, PIL ni fastapi: el mismo arranque que en el navegador (app/browser.py). No es Pyodide de verdad (eso es test_engine.py).
`.venv/bin/python docs/avion/tests/test_balsa_nav.py`"""
import glob, json, os, sys, time

sys.dont_write_bytecode = True
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
sys.path.insert(0, ROOT)
from app import browser as B  # noqa: E402


class Block:
    @staticmethod
    def find_spec(name, path=None, target=None):
        if name.split(".")[0] in ("scipy", "PIL", "fastapi", "ezdxf", "shapely"):
            raise ModuleNotFoundError(name, name=name)


sys.meta_path.insert(0, B._Finder)                               # build123d y OCP, fantasma aunque estén instalados
sys.meta_path.insert(0, Block)
B.start()
import app.balsa_api  # noqa: E402,F401
from mech3d import balsa  # noqa: E402

yes, t0 = [], time.time()
B._used.clear()
for f in sorted(glob.glob(os.path.join(ROOT, "docs/avion/tests/designs/*.json"))):
    r = json.loads(balsa.plans_json(json.load(open(f, encoding="utf-8"))["designs"]["def"]))
    if r["support"]["ok"]:
        yes.append(os.path.basename(f)[:-5])
for m in ("body", "tail", "mass", "sheets", "laser", "pdf", "fold"):
    __import__("mech3d.balsa_" + m)
heavy = [k for k in sys.modules if k.split(".")[0] in ("scipy", "PIL", "ezdxf", "shapely")]
print(f"{len(yes)} tipos salen: {yes}; {time.time() - t0:.1f} s; usó sólidos: {list(B._used)[:3]}; pesados: {heavy[:3]}")
sys.exit(not (len(yes) == 7 and not B._used and not heavy))
