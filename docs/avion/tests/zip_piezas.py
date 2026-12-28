"""Las piezas que trae un ZIP para imprimir, vengan como STL sueltos («Otro» laminador, o el ZIP del servidor) o dentro del proyecto .3mf que arma print3mf.js.
piezas(zipfile.ZipFile) → [(nombre, copias, bytes como STL)]"""
import io
import re
import zipfile


def piezas(z):
    out = []
    for i in z.infolist():
        n = i.filename
        if n.lower().endswith(".stl"):
            out.append((n, int((re.search(r"_x(\d+)\.stl$", n) or [0, 1])[1]), i.file_size))
        elif n.lower().endswith(".3mf"):
            q = zipfile.ZipFile(io.BytesIO(z.read(n)))
            m, cfg = q.read("3D/3dmodel.model"), next((q.read(c).decode("utf-8", "replace") for c in q.namelist() if c.endswith("_settings.config") or c.endswith("_model.config")), "")
            names = re.findall(r'<object id="\d+"[^>]*>\s*<metadata [^>]*key="name" value="([^"]*)"', cfg)
            size = [84 + 50 * o.count(b"<triangle ") for o in m.split(b"<object ")[1:] if b"<mesh>" in o]
            out += [(names[k] if k < len(names) else f"{n} {k + 1}", 1, s) for k, s in enumerate(size)]
    return out
