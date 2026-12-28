"""Se ejecuta al construir la imagen: si un módulo nuevo de la sección de aviones no está en la lista blanca (.dockerignore), la construcción
falla aquí y dice cuál, también si se importa sólo dentro de una función."""
import ast
import os
import sys

ROOT = "/srv"
bad = set()


def there(name):
    p = os.path.join(ROOT, *name.split("."))
    return os.path.isfile(p + ".py") or os.path.isdir(p)


for pkg in ("app", "mech3d"):
    for f in sorted(os.listdir(os.path.join(ROOT, pkg))):
        if not f.endswith(".py"):
            continue
        with open(os.path.join(ROOT, pkg, f), encoding="utf-8") as h:
            tree = ast.parse(h.read())
        for n in ast.walk(tree):
            names = []
            if isinstance(n, ast.Import):
                names = [a.name for a in n.names]
            elif isinstance(n, ast.ImportFrom):
                base = pkg + ("." + n.module if n.module else "") if n.level else n.module or ""
                names = [base + "." + a.name for a in n.names] if base in ("app", "mech3d") else [base]
            for m in names:
                if m.split(".")[0] not in ("app", "mech3d"):
                    continue
                attr = m.count(".") == 1 and isinstance(n, ast.ImportFrom) and not there(m) and not m[len(pkg) + 1:].islower()
                if not there(m) and not attr:
                    bad.add(f"{pkg}/{f} usa «{m}» y ese archivo no está en la imagen: añade !{m.replace('.', '/')}.py a .dockerignore")
if bad:
    sys.exit("\n".join(sorted(bad)))
sys.path.insert(0, ROOT)
from app.public_worker import load  # noqa: E402
load()
# el paquete (deploy/empaqueta.py): si está, tiene que ser de estas mismas fuentes y de este mismo three.js. Si no está, la página sale con los archivos sueltos
if os.path.isdir(os.path.join(ROOT, "deploy", "paquete")):
    from deploy import empaqueta  # noqa: E402
    mal = empaqueta.revisa(None, os.path.join(ROOT, "vendor", "three"))
    if mal:
        sys.exit(f"deploy/paquete no vale ({mal}). Repite deploy/empaqueta.py, o bórralo para publicar con los archivos sueltos")
    print("check: paquete al día")
else:
    print("check: AVISO: sin deploy/paquete, la página sale con los archivos sueltos")
print("check: todos los módulos presentes")
