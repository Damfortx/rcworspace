"""Empaquetado compacto de lo ya hecho (lo usa deploy/precompute.py; lo abre app/static/plane/ready.js EN EL NAVEGADOR del visitante).

Un avión impreso son miles de triángulos: su ZIP ocupa 4 MB por idioma y su PDF de planos, 1 MB por idioma y papel. Aquí se guarda lo que hay dentro, sin
comprimir y ordenado para que Brotli lo reduzca de 3 a 8 veces, y el navegador vuelve a armar el ZIP, el PDF o la respuesta de «piezas». Así viaja menos,
la imagen no crece y el servidor sólo entrega un archivo. Qué se conserva (lo comprueba docs/avion/tests/test_ready.py):
  · piezas (/build): los mismos números, uno a uno.
  · ZIP: los mismos archivos; en los STL, los mismos triángulos y vértices byte a byte (las normales, que los laminadores no usan, se recalculan).
  · PDF: los mismos objetos y dibujos byte a byte una vez descomprimidos.

Formato: [largo de la cabecera, u32 LE][cabecera JSON][datos]. Los datos son «blobs» seguidos; la cabecera dice cuánto mide cada uno.
"""
import io
import json
import re
import zipfile
import zlib

import numpy as np

STL = np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])


def _join(head, blobs):
    head["b"] = [len(b) for b in blobs]
    h = json.dumps(head, ensure_ascii=False, separators=(",", ":")).encode()
    h += b" " * (-len(h) % 4)
    return len(h).to_bytes(4, "little") + h + b"".join(blobs)


def _planes(x):
    """Los bytes de enteros u32 por planos: primero todos los bajos, luego los siguientes…"""
    return np.ascontiguousarray(x, "<u4").view("u1").reshape(-1, 4).T.tobytes()


def _zz(x):
    x = np.asarray(x, "i8")
    return ((x << 1) ^ (x >> 63)).astype("<u4")


def _index(i):
    """Índices de triángulos: casi siempre el siguiente vértice nuevo o uno reciente → distancia al más alto visto."""
    i = np.asarray(i, "i8")
    hi = np.maximum.accumulate(np.concatenate([[-1], i[:-1]])) + 1 if len(i) else i
    return _planes(_zz(hi - i))


# ------------------------------------------------------------------------------------------------ respuesta de /api/plane/build
def build(raw):
    """Las mallas ({"v": […], "i": […]}) salen del JSON; las de la izquierda, que son el espejo de su pareja, ni se guardan."""
    j, blobs, seen = json.loads(raw), [], {}
    for k in ("time_s", "workers", "jobs"):                     # tiempos de este PC: la página diría «en 40 s» de algo que salió al momento
        j.pop(k, None)

    def mesh(m):
        v = np.round(np.array(m["v"], float) * 1000)
        if len(m["v"]) % 3 or not np.array_equal(v / 1000, np.array(m["v"], float)) or (len(v) and abs(v).max() > 2 ** 29):
            raise ValueError("una malla no está en milésimas de milímetro")
        v, i = v.astype("i8").reshape(-1, 3), np.array(m["i"], "i8")
        key = (v.tobytes(), i.tobytes())
        if key in seen:
            return [seen[key], 0]
        w = v * [1, -1, 1]
        if len(i) % 3 == 0:
            for t, perm in enumerate(PERMS, 1):
                k2 = (w.tobytes(), i.reshape(-1, 3)[:, perm].tobytes())
                if k2 in seen:
                    return [seen[k2], t]
        seen[key] = len(blobs) // 2
        blobs.extend([_planes(_zz(np.diff(v, axis=0, prepend=0)).T), _index(i)])
        return [seen[key], 0]

    def walk(o):
        if isinstance(o, list):
            return [walk(x) for x in o]
        if isinstance(o, dict):
            if isinstance(o.get("v"), list) and isinstance(o.get("i"), list):
                return {**{k: x for k, x in o.items() if k not in "vi"}, "$": mesh(o)}
            return {k: walk(x) for k, x in o.items()}
        return o
    return _join({"k": "build", "j": walk(j)}, blobs)


PERMS = ([0, 2, 1], [2, 1, 0], [1, 0, 2])                       # maneras de dar la vuelta a un triángulo (las mismas en ready.js)


# ------------------------------------------------------------------------------------------------ ZIP de piezas
def zips(by_lang):
    """{idioma: (bytes del ZIP, nombre del archivo)} → un paquete para todos: sólo cambian los nombres y los textos."""
    Z = {la: zipfile.ZipFile(io.BytesIO(b)) for la, (b, _) in by_lang.items()}
    names = {la: z.namelist() for la, z in Z.items()}
    first = next(iter(Z))
    files, blobs, seen = [], [], {}
    for n, nm in enumerate(names[first]):
        data = {la: Z[la].read(names[la][n]) for la in Z}
        e = {"n": {la: names[la][n] for la in Z}}
        if nm.endswith(".stl"):
            d = data[first]
            if any(x != d for x in data.values()):
                raise ValueError("una pieza cambia con el idioma")
            a = np.frombuffer(d, STL, -1, 84)
            if int.from_bytes(d[80:84], "little") != len(a) or a["a"].any():
                raise ValueError(f"{nm}: STL con algo que no se guarda")
            v = a["v"]
            w = v.copy()
            w[:, :, 1] *= -1
            key, mir = v.tobytes(), w[:, [0, 2, 1]].tobytes()
            e["h"] = d[:80].rstrip(b"\0 ").decode("latin-1")
            e["p"] = d[79:80].decode("latin-1")                 # con qué se rellena la cabecera
            if d[:80] != e["h"].encode("latin-1").ljust(80, d[79:80]):
                raise ValueError(f"{nm}: cabecera STL inesperada")
            if key in seen or mir in seen:
                e["s"] = [seen[key], 0] if key in seen else [seen[mir], 1]
            else:
                seen[key] = len(blobs) // 2
                e["s"] = [seen[key], 0]
                u, at, inv = np.unique(np.ascontiguousarray(v.reshape(-1, 3)).view("V12").ravel(), return_index=True, return_inverse=True)
                o = np.argsort(at)
                rank = np.empty_like(o)
                rank[o] = np.arange(len(o))
                blobs.extend([_planes(u[o].view("<u4").reshape(-1, 3).T), _index(rank[inv.ravel()])])
        else:
            e["t"] = {la: x.decode("utf-8") for la, x in data.items()}
        files.append(e)
    return _join({"k": "zip", "files": files, "cd": {la: cd for la, (_, cd) in by_lang.items()}}, blobs)


# ------------------------------------------------------------------------------------------------ PDF (los escribe mech3d a mano: objetos 1…n, xref y trailer)
def _objects(b):
    x = int(re.search(rb"startxref\n(\d+)\n%%EOF\n$", b)[1])
    offs = [int(m) for m in re.findall(rb"(\d{10}) 00000 n \n", b[x:])]
    out = []
    for i, (o, e) in enumerate(zip(offs, offs[1:] + [x]), 1):
        s, pre = b[o:e], b"%d 0 obj\n" % i
        if not (s.startswith(pre) and s.endswith(b"\nendobj\n")):
            raise ValueError("PDF inesperado")
        s = s[len(pre):-8]
        m = re.search(rb"/Length (\d+)([^\n]*/FlateDecode[^\n]*>>\nstream\n)", s)
        if m:
            n = int(m[1])
            if s[m.end() + n:] != b"\nendstream":
                raise ValueError("PDF inesperado")
            out.append((s[:m.start(1)], m[2], zlib.decompress(s[m.end():m.end() + n])))
        else:
            out.append((s, None, None))
    return b[:offs[0]], out, b[b.index(b"trailer", x):b.rindex(b"startxref")]


def pdfs(docs):
    """{variante: bytes del PDF} → un paquete; los dibujos iguales van una vez y los parecidos, juntos."""
    P = {k: _objects(b) for k, b in docs.items()}
    blobs, seen, heads = [], {}, {k: {"a": a.decode("latin-1"), "z": z.decode("latin-1"), "o": []} for k, (a, _, z) in P.items()}
    for i in range(max(len(p[1]) for p in P.values())):
        for k, (_, objs, _) in P.items():
            if i < len(objs):
                pre, mid, data = objs[i]
                if data is None:
                    heads[k]["o"].append(pre.decode("latin-1"))
                    continue
                if data not in seen:
                    seen[data] = len(blobs)
                    blobs.append(data)
                heads[k]["o"].append([pre.decode("latin-1"), seen[data], mid.decode("latin-1")])
    return _join({"k": "pdf", "docs": heads}, blobs)
