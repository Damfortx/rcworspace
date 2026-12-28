"""Prototipo del formato láser: escribe SVG + DXF R2000 y los vuelve a leer para comprobarlos. Sólo numpy; ezdxf para el DXF."""
import io, math, re, xml.etree.ElementTree as ET
import numpy as np
OPS = [("MARK", "#000000", 7), ("CUT_IN", "#0000FF", 5), ("CUT_OUT", "#FF0000", 1)]     # orden = orden de trabajo
HEX = {n: h for n, h, _ in OPS}; NS = "{http://www.w3.org/2000/svg}"

def area(P):
    x, y = np.asarray(P, float).T
    return 0.5 * float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y))

def crosses(P):
    """Pares de lados no vecinos que se cortan (contorno cerrado)."""
    A = np.asarray(P, float); B = np.roll(A, -1, 0); n = len(A)
    c = lambda O, U, V: (U[..., 0]-O[..., 0])*(V[..., 1]-O[..., 1]) - (U[..., 1]-O[..., 1])*(V[..., 0]-O[..., 0])
    i, j = np.triu_indices(n, 2); k = ~((i == 0) & (j == n-1)); i, j = i[k], j[k]
    return int(((c(A[i], B[i], A[j])*c(A[i], B[i], B[j]) < 0) & (c(A[j], B[j], A[i])*c(A[j], B[j], B[i]) < 0)).sum())

def offset(P, d, limit=2.0):
    """Contorno cerrado desplazado d mm hacia FUERA del material encerrado (d<0: hacia dentro), con esquinas a inglete."""
    P = np.asarray(P, float); P = P[np.hypot(*(P - np.roll(P, 1, 0)).T) > 1e-6]
    if area(P) < 0: P = P[::-1]
    e = np.roll(P, -1, 0) - P; e /= np.hypot(*e.T)[:, None]
    n1 = np.c_[e[:, 1], -e[:, 0]]; n0 = np.roll(n1, 1, 0)
    b = n0 + n1; k = 2.0 / np.maximum((b**2).sum(1), 4 / limit**2)
    return P + d * b * k[:, None]

def write_svg(items, W, H):
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           f'<svg xmlns="http://www.w3.org/2000/svg" version="1.1" width="{W:g}mm" height="{H:g}mm" viewBox="0 0 {W:g} {H:g}">']
    for op, hx, _ in OPS:
        out.append(f'<g id="{op}">')
        for o, P, closed in items:
            if o == op:
                d = "M" + " L".join(f"{x:.3f},{H - y:.3f}" for x, y in P) + (" Z" if closed else "")
                out.append(f'<path style="fill:none;stroke:{hx};stroke-width:0.025" d="{d}"/>')
        out.append("</g>")
    return "\n".join(out + ["</svg>", ""])

def write_dxf(items, W, H):
    import ezdxf
    doc = ezdxf.new("R2000"); doc.header["$INSUNITS"] = 4; doc.header["$MEASUREMENT"] = 1
    for n, _, aci in OPS: doc.layers.add(n, color=aci)
    m = doc.modelspace()
    for op, _, aci in OPS:
        for o, P, closed in items:
            if o == op: m.add_lwpolyline([(round(float(x), 4), round(float(y), 4)) for x, y in P], close=closed, dxfattribs={"layer": op, "color": aci})
    s = io.StringIO(); doc.write(s); return s.getvalue()

def read_svg(txt):
    """Lee como LaserGRBL: 96 ppp, viewBox separado por espacios, color sólo en style=."""
    r = ET.fromstring(txt); mm = lambda s: float(re.fullmatch(r"([\d.]+)mm", s)[1])
    W, H = mm(r.get("width")), mm(r.get("height")); vb = [float(v) for v in r.get("viewBox").split(" ")]
    assert vb[:2] == [0, 0] and abs(W - vb[2]) < 1e-9 and abs(H - vb[3]) < 1e-9, "escala"
    out = []
    for g in r:
        assert g.tag == NS + "g" and not g.get("transform")
        for p in g:
            assert p.tag == NS + "path" and set(p.keys()) == {"style", "d"}, p.tag
            col = re.search(r"stroke:(#[0-9A-F]{6});", p.get("style"))[1]
            d = p.get("d"); assert re.fullmatch(r"M[-\d.,]+( L[-\d.,]+)+( Z)?", d), d[:40]
            P = np.array([[float(a), H - float(b)] for a, b in re.findall(r"(-?[\d.]+),(-?[\d.]+)", d)])
            out.append((next(n for n, h in HEX.items() if h == col), P, d.endswith("Z")))
    return out, W, H

def read_dxf(txt):
    import ezdxf
    doc = ezdxf.read(io.StringIO(txt)); a = doc.audit(); assert not a.errors, a.errors
    assert doc.dxfversion == "AC1015" and doc.header["$INSUNITS"] == 4
    assert {e.dxftype() for e in doc.modelspace()} == {"LWPOLYLINE"}
    return [(e.dxf.layer, np.array([(x, y) for x, y in e.get_points("xy")]), bool(e.closed)) for e in doc.modelspace()]

def check(items, W, H, margin=3.0, gap=1.5, min_edge=0.02):
    bad = []; seen = {}
    pip = lambda p, Q: (lambda A, B: bool((((A[:, 1] > p[1]) != (B[:, 1] > p[1])) & (p[0] < (B[:, 0]-A[:, 0])*(p[1]-A[:, 1])/np.where(B[:, 1] == A[:, 1], 1e-12, B[:, 1]-A[:, 1])+A[:, 0])).sum() % 2))(Q, np.roll(Q, -1, 0))
    outs = [P for o, P, c in items if o == "CUT_OUT"]
    for i, (o, P, c) in enumerate(items):
        if o != "MARK" and not c: bad.append(f"{i}: corte abierto")
        if not np.isfinite(P).all(): bad.append(f"{i}: NaN")
        if P.min() < margin - 1e-6 or P[:, 0].max() > W - margin + 1e-6 or P[:, 1].max() > H - margin + 1e-6: bad.append(f"{i}: fuera de la plancha")
        if c and np.hypot(*(P - np.roll(P, 1, 0)).T).min() < min_edge: bad.append(f"{i}: lado < {min_edge}")
        if c and crosses(P): bad.append(f"{i}: se cruza consigo mismo")
        if o != "CUT_OUT" and sum(all(pip(q, Q) for q in P) for Q in outs) != 1: bad.append(f"{i}: {o} no está dentro de una sola pieza")
        Q = np.vstack([P, P[:1]]) if c else P
        for a, b in zip(np.round(Q[:-1], 2), np.round(Q[1:], 2)):
            k = tuple(sorted((tuple(a), tuple(b))))
            if k in seen: bad.append(f"{i}: línea repetida con {seen[k]} en {k}")
            seen[k] = i
    dense = [np.vstack([a + (b-a)*t for a, b in zip(P, np.roll(P, -1, 0)) for t in np.linspace(0, 1, max(2, int(np.hypot(*(b-a))/0.5)+1))[:-1, None]]) for P in outs]
    for i in range(len(dense)):
        for j in range(i):
            g = min(np.hypot(*(dense[j] - q).T).min() for q in dense[i])
            if g < gap: bad.append(f"piezas {j} y {i} a {g:.2f} mm")
    ranks = [[n for n, _, _ in OPS].index(o) for o, _, _ in items]
    if ranks != sorted(ranks): bad.append("orden")
    return bad
