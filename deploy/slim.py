"""Se ejecuta al construir la imagen: quita de site-packages lo que esta aplicación no usa (unos 150 MB) y sustituye IPython, que build123d
sólo importa para los cuadernos Jupyter, por un paquete vacío con los tres nombres que pide (menos memoria y arranque más rápido)."""
import os
import shutil
import site

SP = site.getsitepackages()[0]


def rm(*names):
    for n in names:
        p = os.path.join(SP, n)
        shutil.rmtree(p, ignore_errors=True) if os.path.isdir(p) else os.path.exists(p) and os.unlink(p)


def put(path, text):
    p = os.path.join(SP, path)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w") as f:
        f.write(text)


rm("threejs_materials/pbr_properties")                          # biblioteca de materiales para dibujar en cuadernos
rm("IPython", "jedi", "parso", "prompt_toolkit", "pygments", "wcwidth", "matplotlib_inline", "stack_data", "pure_eval", "executing", "asttokens",
   "ipython_pygments_lexers.py", "pexpect", "ptyprocess", "traitlets")
put("IPython/__init__.py", "")
put("IPython/lib/__init__.py", "")
put("IPython/lib/pretty.py", "RepresentationPrinter = object\n\n\ndef pretty(o, *a, **k):\n    return repr(o)\n")
put("IPython/display.py", "class HTML(str):\n    pass\n\n\ndef display(*a, **k):\n    pass\n")
for base, ds, fs in os.walk(SP):
    for d in list(ds):
        if d in ("tests", "test", "__pycache__") and "numpy/_core" not in base:
            shutil.rmtree(os.path.join(base, d), ignore_errors=True)
            ds.remove(d)
    for f in fs:
        if f.endswith((".pyi", ".a", ".h", ".pxd")):
            os.unlink(os.path.join(base, f))
