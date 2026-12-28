"""Revisa el ZIP bajado de «Convertir» sin usar nada de nuestro JavaScript: numpy, scipy y lib3mf.   python revisar_zip.py <modelo.zip> [<modelo.json>]
Cada STL: cerrado, orientado, un cuerpo, cabe en la cama tal como viene, apoya plano y tiene grosor. Con el .json (dónde va cada pieza), arma otra vez el avión desde los STL y mira que las piezas no se
pisen, que a los dos lados de cada corte la sección sea la misma, que las varillas entren, que los mandos giren ±20° y que lo armado siga la piel del modelo."""
import json, sys, tempfile, zipfile, os, itertools
import numpy as np
np.seterr(all="ignore")
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree
from scipy import ndimage
import lib3mf
W3 = lib3mf.get_wrapper(); UP = [(1, 2, 0), (2, 0, 1), (0, 1, 2)]; mal = 0; AVISO = []
def ok(que, v, x=""):
    global mal; mal += not v; print(("  bien  " if v else "  MAL   ") + que + (f"  [{x}]" if x != "" else ""), flush=True); return v
def leer(b):
    n = int(np.frombuffer(b, "<u4", 1, 80)[0]); assert len(b) == 84 + 50 * n, "tamaño del STL"; r = np.frombuffer(b, np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]), n, 84); P = r["v"].reshape(-1, 3).astype(np.float64)
    U, i = np.unique(r["v"].reshape(-1, 3), axis=0, return_inverse=True); return U.astype(np.float64), i.reshape(-1, 3), r["n"].astype(np.float64)
def bits(V, T):
    e = np.vstack([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]); n = len(V); k = e[:, 0].astype(np.int64) * n + e[:, 1]; r = e[:, 1].astype(np.int64) * n + e[:, 0]; u, c = np.unique(k, return_counts=True); abiertas = int((~np.isin(k, u[np.isin(u, r)]) | ~np.isin(r, u)).sum()); dobles = int((c > 1).sum())
    a = coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), shape=(n, n)); _, l = connected_components(a, directed=False); p = V[T]; v6 = np.einsum("ij,ij->i", p[:, 0], np.cross(p[:, 1], p[:, 2])) / 6; vols = np.bincount(l[T[:, 0]], v6); return abiertas, dobles, vols, float(v6.sum())
def de3mf(b):
    m = W3.CreateModel(); r = m.QueryReader("stl"); r.ReadFromBuffer(b); it = m.GetMeshObjects(); it.MoveNext(); o = it.GetCurrentMeshObject(); return o.IsManifoldAndOriented(), o.GetTriangleCount()
def grosor(V, T, n=700, seed=1):
    """rayos hacia dentro desde puntos de la superficie → distancia hasta la otra cara"""
    g = np.random.default_rng(seed); A, B, C = (V[T[:, i]].astype(np.float32) for i in range(3)); N = np.cross(B - A, C - A); a = np.linalg.norm(N, axis=1); t = g.choice(len(T), n, p=a / a.sum()); u, v = g.random((2, n)); s = u + v > 1; u[s], v[s] = 1 - u[s], 1 - v[s]
    P = A[t] + u[:, None] * (B[t] - A[t]) + v[:, None] * (C[t] - A[t]); D = -N[t] / a[t][:, None]; O = P + 1e-3 * D; E1, E2 = B - A, C - A; out = np.full(n, 1e9); cara = np.zeros(n, np.int64); NN = N / np.maximum(a, 1e-20)[:, None]
    for i in range(0, n, 8):
        d, o = D[i:i + 8, None].astype(np.float32), O[i:i + 8, None].astype(np.float32); h = np.cross(d, E2[None]); f = np.einsum("ijk,jk->ij", h, E1); f = np.where(np.abs(f) < 1e-12, np.nan, f); s = o - A[None]; uu = np.einsum("ijk,ijk->ij", s, h) / f; q = np.cross(s, E1[None]); vv = np.einsum("ijk,ijk->ij", np.broadcast_to(d, q.shape), q) / f; w = np.einsum("jk,ijk->ij", E2, q) / f
        with np.errstate(invalid="ignore"): w = np.where((uu >= -1e-5) & (vv >= -1e-5) & (uu + vv <= 1.00001) & (w > 1e-3), w, 1e9)
        w = np.nan_to_num(w, nan=1e9); out[i:i + 8] = w.min(1); cara[i:i + 8] = w.argmin(1)
    return (out + 1e-3)[np.einsum("ij,ij->i", NN[cara], NN[t]) < -0.7]                       # sólo cara contra cara: junto a una esquina el rayo sale enseguida y eso no es una pared fina

# ------------------------------------------------------------------ el avión armado: por cada columna de una rejilla, los tramos macizos de cada pieza
class Tramos:
    def __init__(s, V, T, eje=2, h=0.8):
        a, b = [(1, 2), (2, 0), (0, 1)][eje]; s.h, s.ejes = h, (a, b, eje); X = (V[:, a] + 3000.137) / h; Y = (V[:, b] + 3000.271) / h; Z = V[:, eje]; x, y, z = X[T], Y[T], Z[T]; x0, x1 = np.ceil(x.min(1)).astype(int), np.floor(x.max(1)).astype(int); y0, y1 = np.ceil(y.min(1)).astype(int), np.floor(y.max(1)).astype(int); w, hh = np.maximum(0, x1 - x0 + 1), np.maximum(0, y1 - y0 + 1); m = w * hh; K, ZZ = [], []
        o = np.nonzero(m)[0]; cs = np.cumsum(m[o]); part = np.searchsorted(cs, np.arange(0, cs[-1] if len(cs) else 0, 4_000_000)); part = list(dict.fromkeys(part.tolist())) + [len(o)]
        for i0, i1 in zip(part[:-1], part[1:]):
            q = o[i0:i1]; r = np.repeat(q, m[q]); st = np.repeat(np.cumsum(m[q]) - m[q], m[q]); k = np.arange(len(r)) - st; px = x0[r] + k % w[r]; py = y0[r] + k // w[r]; ax, ay = x[r, 0], y[r, 0]; d1x, d1y, d2x, d2y = x[r, 1] - ax, y[r, 1] - ay, x[r, 2] - ax, y[r, 2] - ay; D = d1x * d2y - d1y * d2x
            with np.errstate(all="ignore"): u = ((px - ax) * d2y - (py - ay) * d2x) / D; v = ((py - ay) * d1x - (px - ax) * d1y) / D
            g = (np.abs(D) > 1e-12) & (u >= 0) & (v >= 0) & (u + v <= 1); K.append(px[g].astype(np.int64) * 100000 + py[g]); r, u, v = r[g], u[g], v[g]; ZZ.append(z[r, 0] + u * (z[r, 1] - z[r, 0]) + v * (z[r, 2] - z[r, 0]))
        K, ZZ = (np.concatenate(K), np.concatenate(ZZ)) if K else (np.zeros(0, np.int64), np.zeros(0)); i = np.lexsort((ZZ, K)); K, ZZ = K[i], ZZ[i]; u, st, c = np.unique(K, return_index=True, return_counts=True); par = np.repeat(c % 2 == 0, c); s.raras = int((c % 2).sum()); K, ZZ = K[par], ZZ[par]; s.k, s.a, s.b = K[::2], ZZ[::2], ZZ[1::2]
    def dentro(s, P):
        """¿está cada punto dentro de la pieza? (por la columna más cercana de la rejilla)"""
        a, b, e = s.ejes; k = np.rint((P[:, a] + 3000.137) / s.h).astype(np.int64) * 100000 + np.rint((P[:, b] + 3000.271) / s.h).astype(np.int64); r = np.zeros(len(P), bool); i0, i1 = np.searchsorted(s.k, k), np.searchsorted(s.k, k, "right"); z = P[:, e]
        for j in range(int((i1 - i0).max(initial=0))): g = i0 + j < i1; q = i0[g] + j; r[g] |= (z[g] > s.a[q]) & (z[g] < s.b[q])
        return r
    def seccion(s, c):
        g = (s.a < c) & (s.b > c); return s.k[g]
def pisan(p, q, holgura=0.0):
    """mm³ en que se pisan dos piezas, quitando a cada tramo la holgura de la rejilla"""
    K = np.concatenate([p.k, p.k, q.k, q.k]); Z = np.concatenate([p.a + holgura, p.b, q.a + holgura, q.b]); D = np.concatenate([np.ones(len(p.k)), -np.ones(len(p.k)), np.ones(len(q.k)), -np.ones(len(q.k))]); c = np.isin(K, p.k) & np.isin(K, q.k); K, Z, D = K[c], Z[c], D[c]
    if not len(K): return 0.0
    i = np.lexsort((D, Z, K)); K, Z, D = K[i], Z[i], D[i]; n = np.cumsum(D); g = (n[:-1] >= 2) & (K[:-1] == K[1:]); return float((Z[1:] - Z[:-1])[g].sum() * p.h ** 2)
def malla(k): x, y = k // 100000, k % 100000; return x, y
def iguales(a, b):
    """parecido de dos secciones (misma rejilla): rellenas por dentro, y tal cual"""
    if not len(a) or not len(b): return 0, 0
    x, y = malla(np.concatenate([a, b])); x0, y0 = x.min() - 2, y.min() - 2; F = []
    for k in (a, b): m = np.zeros((x.max() - x0 + 3, y.max() - y0 + 3), bool); i, j = malla(k); m[i - x0, j - y0] = True; F.append(m)
    G = [ndimage.binary_fill_holes(ndimage.binary_closing(m, iterations=1)) for m in F]; d = ndimage.binary_dilation; return ((G[0] & d(G[1])).sum() + (G[1] & d(G[0])).sum()) / max(1, G[0].sum() + G[1].sum()), (F[0] & ndimage.binary_dilation(F[1])).sum() / max(1, F[0].sum())
def gira(V, a, b, g):
    a, b = np.array(a), np.array(b); u = (b - a) / np.linalg.norm(b - a); c, s = np.cos(np.radians(g)), np.sin(np.radians(g)); P = V - a; return a + P * c + np.cross(u, P) * s + np.outer(P @ u, u) * (1 - c)

def revisar(fz, fj=None):
    print("==", os.path.basename(fz)); z = zipfile.ZipFile(fz); ok("el ZIP está sano", z.testzip() is None, f"{len(z.namelist())} archivos, {os.path.getsize(fz) / 1e6:.1f} MB"); J = json.load(open(fj)) if fj else None; bed = J["C"]["bed"] if J else [220, 220, 250]; wall = J["C"]["wall"] if J else 0.84
    N = [n for n in z.namelist() if n.lower().endswith(".stl")]; S = {}; fallos, fino, alto, cm3 = [], [], [], 0
    for n in N:
        b = z.read(n); V, T, nn = leer(b); ab, do, vols, vol = bits(V, T); buena, nt = de3mf(b); s = V.max(0) - V.min(0); cuerpos = int((vols > 0).sum()); w = []
        if ab or do: w.append(f"abiertas {ab} repetidas {do}")
        if not buena or nt != len(T): w.append(f"lib3mf: {buena} {nt}/{len(T)}")
        if cuerpos != 1 or vol <= 0: w.append(f"cuerpos {cuerpos}, {vol:.0f} mm³")
        if s[0] > bed[0] + .01 or s[1] > bed[1] + .01 or s[2] > bed[2] + .01: w.append(f"no cabe {s.round(1)}")
        p = V[T]; Nn = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]); area = np.linalg.norm(Nn, axis=1) / 2; piso = area[(p[:, :, 2].max(1) < 0.25)].sum()                        # lo que toca la primera capa
        if piso < 12: w.append(f"apoya en {piso:.1f} mm²")
        if (np.einsum("ij,ij->i", Nn, nn) < -1e-6 * area.max()).sum() > 0: w.append("normales al revés")
        g = grosor(V, T); lim = 0.8 * min(wall, 0.84); q = (g < lim).mean() * 100; m = np.percentile(g, 1)
        if q > 2.5 and "cuerno" not in n and "horn" not in n: fino.append(f"{n.split('/')[-1]} {q:.1f} % < {lim:.2f}")
        if w: fallos.append((n, w))
        S[n] = (V, T, vol, float(np.median(g)), m); cm3 += vol / 1000
    ok(f"{len(N)} STL: cerrados, orientados, un cuerpo, caben en {bed[0]}×{bed[1]}×{bed[2]} y apoyan", not fallos, fallos[:4] if fallos else f"{sum(len(s[1]) for s in S.values())} triángulos, {cm3:.0f} cm³"); ok("grosor: menos del 2,5 % de cada pieza baja del 80 % de la pared (los nervios de dentro son de 0,84)", not fino, "; ".join(fino) or f"mediana {np.median([s[3] for s in S.values()]):.2f}, el 1 % más fino de la peor {min(s[4] for s in S.values()):.2f} mm")
    txt = [n for n in z.namelist() if n.endswith(".txt")]; t = z.read(txt[0]).decode(); faltan = [n for n in N if n not in t]; ok("la guía nombra todos los archivos", not faltan, faltan[:4]); ok("sin huecos en los textos", not any(q in "".join(z.read(x).decode() for x in txt) for q in ("undefined", "NaN", "{", "null", "[object")))
    if J and all("bits" in m for m in J["made"]): armar(J, S, wall)
    elif J: print("  (del teléfono no se guarda dónde va cada pieza: no se arma)")
def armar(J, S, wall):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); A = {}; usados = set()
    # qué archivo es cada pieza: por su caja y su volumen (el nombre va traducido)
    for m in J["made"]:
        if m["id"] == "horn" or m.get("free"): continue
        for k, b in enumerate(m["bits"]):
            i, j, u = UP[m["up"]]; c, s = np.cos(np.radians(b["turn"])), np.sin(np.radians(b["turn"])); lo, hi = np.array(b["lo"]), np.array(b["hi"]); boca = -1 if b.get("down") else 1
            for izq in ((False, True) if m["side"] else (False,)):
                best = None
                for n, (V, T, vol, *_r) in S.items():
                    if n in usados: continue
                    f = n.split("/")[-1].lower(); es = "izquierda" in f or "left" in f
                    if m["side"] and es != izq or abs(V[:, 2].max() - (hi - lo)[u]) > .02: continue
                    P = np.empty_like(V); X, Y, Z = V[:, 0] * (-1 if izq else 1), V[:, 1] * boca, V[:, 2] * boca; p = X * c + Y * s; q = -X * s + Y * c; P[:, i] = p; P[:, j] = q; P[:, u] = Z
                    e = np.abs((P.max(0) - P.min(0)) - (hi - lo)).max()
                    if e < .05 and (len(m["bits"]) > 1 or abs(vol - m["vol"]) < 1e-3 * m["vol"] + 1): best = (n, P + (lo - P.min(0)), T); break
                if not best: ok(f"encuentro {m['id']} en el ZIP", False); continue
                n, P, T = best; usados.add(n)
                if izq: P = P * [1, -1, 1]; T = T[:, ::-1]
                A[(m["id"], "i" if izq else "d" if m["side"] else "", k)] = (P, T if izq else T, m)
    ok("cada pieza del avión tiene su archivo", True, f"{len(A)} colocadas, {len(S) - len(usados)} sueltas (cuernos)"); R = {k: Tramos(P, T) for k, (P, T, _) in A.items()}; cr = max(r.raras for r in R.values()); L = list(A); caja = {k: (A[k][0].min(0), A[k][0].max(0)) for k in L}; junto = lambda a, b: (caja[a][0] < caja[b][1] + .1).all() and (caja[b][0] < caja[a][1] + .1).all()
    vec = [(a, b, pisan(R[a], R[b], .06)) for a, b in itertools.combinations(L, 2) if junto(a, b)]; vec = [(a, b, v if v <= 25 else min(v, *(pisan(Tramos(*A[a][:2], e), Tramos(*A[b][:2], e), .06) for e in (0, 1)))) for a, b, v in vec];      # (dos caras a ras de un corte engañan en una dirección, no en las tres)
    malos = [(f"{a[0]}{a[1]} y {b[0]}{b[1]}", round(v)) for a, b, v in vec if v > 25]; ok("armado: ninguna pieza se mete en otra", not malos, malos[:6] or f"{len(vec)} parejas, la que más {max([v for *_x, v in vec] or [0]):.1f} mm³")
    sec = []
    for kind, eje in (("body", 0), ("wing", 1)):
        X = {k: Tramos(P, T, eje, .5) for k, (P, T, m) in A.items() if m["group"] == kind and k[1] != "i" and not any(q in k[0] for q in ("hatch", "cradle", "aileron"))}
        for c in J["cuts"][kind]:
            a = [x.seccion(c - .35) for x in X.values()]; b = [x.seccion(c + .35) for x in X.values()]; f, g = iguales(np.concatenate(a), np.concatenate(b)); sec.append((f"{kind} {c:.0f}", round(100 * float(f), 1), round(100 * float(g), 1)))
    ok("a los dos lados de cada corte, la misma sección", all(g > 97 or (f > 90 and g > 90) for _, f, g in sec), "corte, % relleno, % pared: " + str(sec)); T0 = []      # (si el corte cae en la boca del ala el contorno queda abierto y no se puede rellenar: manda la pared)
    for t in J["tubes"]:
        for sg in ((1, -1) if t.get("side") else (1,)):                                 # distancia de cada superficie al eje de la varilla: nunca menos que su radio; y el eje, siempre por fuera del macizo
            a, b = np.array(t["a"]) * [1, sg, 1], np.array(t["b"]) * [1, sg, 1]; l = np.linalg.norm(b - a); u = (b - a) / l; eje = a + np.linspace(.004, .996, 300)[:, None] * (b - a); Rr = t["d"] / 2; cerca, roza, cuenta, sujeta = 9.0, 0, 1, np.zeros(int(l) + 1, bool)
            for P, T, _ in A.values():
                s = (P - a) @ u; r = np.linalg.norm(P - a - np.outer(s, u), axis=1); g = (r[T].min(1) < Rr + 6) & (s[T].max(1) > .5) & (s[T].min(1) < l - .5); p = P[T[g]]
                if not len(p): continue
                m = 40; w = np.array([(i / m, j / m, 1 - (i + j) / m) for i in range(m + 1) for j in range(m + 1 - i)]) if len(p) < 3000 else np.array([(i / 12, j / 12, 1 - (i + j) / 12) for i in range(13) for j in range(13 - i)]); q = np.einsum("kj,njx->nkx", w, p).reshape(-1, 3); s = (q - a) @ u; r = np.linalg.norm(q - a - np.outer(s, u), axis=1); d = (s > .3) & (s < l - .3); cerca = min(cerca, r[d].min(initial=9)); roza += int((r[d] < Rr).sum()); cuenta += int((d & (r < Rr + .5)).sum()); sujeta[s[d & (r < Rr + .5)].astype(int)] = True
            T0.append((t["s"], sg, t["d"], round(l), round(float(cerca - Rr), 2), round(100 * roza / cuenta, 2), round(100 * float(sujeta.mean())), int((sum(x.dentro(eje) for x in R.values()) > 0).sum())))
    ok("las varillas entran sin tocar nada", all(q[4] > -.6 and q[5] < 1 and q[7] == 0 for q in T0), "ala, lado, ø, largo, aire en el punto más justo, % del agujero que roza, % del largo sujeto, puntos del eje tapados: " + str(T0)); G = []
    for k in L:
        m = A[k][2]
        if not m["hinge"] or k[1] == "i": continue
        P, T, _ = A[k]; o = [q for q in L if q != k and junto(q, k)]; r0 = sum(pisan(R[k], R[q], .06) for q in o)
        for g in (-20, 20): r = Tramos(gira(P, *m["hinge"], g), T); G.append((k[0], g, round(sum(pisan(r, R[q], .06) for q in L if q != k) - r0, 1)))
    ok("los mandos giran ±20° sin tocar", all(q[2] < 12 for q in G), G); pts = np.array(J["piel"]); Q = []
    for P, T, m in A.values():
        p = P[T]; N = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]); ar = np.linalg.norm(N, axis=1) / 2; n = int(ar.sum() / .6); g = np.random.default_rng(3); t = g.choice(len(T), n, p=ar / ar.sum()); u, v = g.random((2, n)); s = u + v > 1; u[s], v[s] = 1 - u[s], 1 - v[s]; Q.append(p[t, 0] + u[:, None] * (p[t, 1] - p[t, 0]) + v[:, None] * (p[t, 2] - p[t, 0]))
    pts = pts[pts[:, 1] >= 0]; der = cKDTree(np.concatenate(Q)).query(pts, workers=2)[0]; dentro = der > 1.2
    for eje in (0, 1, 2):                                                       # piel que en su modelo queda enterrada en otra parte (el ala dentro del cuerpo): no se hace, y no cuenta
        x = [Tramos(P, T, eje, 1.0) for P, T, _ in A.values()]; a, b, e = x[0].ejes; k = np.rint((pts[:, a] + 3000.137)).astype(np.int64) * 100000 + np.rint((pts[:, b] + 3000.271)).astype(np.int64); lo, hi = np.full(len(pts), 1e9), np.full(len(pts), -1e9)
        for y in x: i0, i1 = np.searchsorted(y.k, k), np.searchsorted(y.k, k, "right"); g = i1 > i0; lo[g] = np.minimum(lo[g], y.a[i0[g]]); hi[g] = np.maximum(hi[g], y.b[i1[g] - 1])
        dentro &= (pts[:, e] > lo + .5) & (pts[:, e] < hi - .5)
    der = der[~dentro]; ok("lo armado sigue la piel de su modelo", np.percentile(der, 50) < .8 and (der < 1.2).mean() > .93, f"lado derecho: mitad a {np.percentile(der, 50):.2f} mm (la muestra ya deja 0,4), el {100 * (der < 1.2).mean():.1f} % a menos de 1,2 mm, el {100 * (der > 5).mean():.1f} % a más de 5 (sin contar {100 * dentro.mean():.0f} % que en el modelo está tapado); quitado: {J['gone']}"); print("  columnas dudosas:", cr)
if __name__ == "__main__":
    for f in sys.argv[1:]:
        if f.endswith(".zip"): j = f[:-4] + ".json"; revisar(f, j if os.path.exists(j) else None)
    print("MAL:", mal); sys.exit(1 if mal else 0)
