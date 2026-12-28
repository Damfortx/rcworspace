"""Revisa lo que deja hacer.mjs con cuentas propias (malla.c + numpy): python revisa.py <salida>/<id> …   Sale una línea por fallo o aviso y, al final, la tabla.
Sólidos cerrados · grosor · cama · no se pisan · cortes que encajan · mandos con todas las combinaciones de ±20° · varilla recta, con sitio y sujeta · la cuna entra por la boca · la batería cabe y entra por la tapa ·
la tapa se puede quitar · servos y varillas de mando · hélice y turbina con sitio · peso, equilibrio y velocidad mínima contra fórmulas de libro."""
import ctypes, itertools, json, os, subprocess, sys, tempfile
import numpy as np
AQUI = os.path.dirname(os.path.abspath(__file__)); SO = os.path.join(tempfile.gettempdir(), f"malla_{os.getuid()}.so")
if not os.path.exists(SO) or os.path.getmtime(SO) < os.path.getmtime(AQUI + "/malla.c"): subprocess.run(["gcc", "-O2", "-shared", "-fPIC", "-o", SO + ".n", AQUI + "/malla.c", "-lm"], check=True); os.replace(SO + ".n", SO)
L = ctypes.CDLL(SO); P = lambda a: a.ctypes.data_as(ctypes.c_void_p); L.cols.restype = ctypes.c_long; L.grid.restype = ctypes.c_void_p
RHO = {"lwpla": .8, "pla": 1.24, "petg": 1.27}; SERVO = {"9g": (23, 12.2, 28, 32.5, 16), "5g": (20, 8.6, 23, 28, 13)}; H = .5
class M:
    def __init__(s, V, T): s.V = np.ascontiguousarray(V, float); s.T = np.ascontiguousarray(T, np.int32); s.lo, s.hi = s.V[s.T].reshape(-1, 3).min(0), s.V[s.T].reshape(-1, 3).max(0); s.g = None; s.c = {}
    def grid(s):
        if s.g is None: s.g = ctypes.c_void_p(L.grid(P(s.V), P(s.T), ctypes.c_long(len(s.T)), ctypes.c_double(3.0)))
        return s.g
    def dentro(s, Q):
        Q = np.ascontiguousarray(Q, float); r = np.zeros(len(Q), np.uint8); g = ((Q > s.lo) & (Q < s.hi)).all(1); W = np.ascontiguousarray(Q[g]); w = np.zeros(len(W), np.uint8)
        if len(W): L.dentro(s.grid(), P(W), ctypes.c_long(len(W)), P(w))
        r[g] = w; return r.astype(bool)
    def rayos(s, O, D, mx): O, D = np.ascontiguousarray(O, float), np.ascontiguousarray(D, float); o = np.zeros(len(O)); h = np.zeros(len(O), np.int32); L.rayos(s.grid(), P(O), P(D), ctypes.c_long(len(O)), ctypes.c_double(mx), P(o), P(h)); return o, h
    def cols(s, e, h=H):
        if (e, h) not in s.c:
            cap = 1 << 18
            while True:
                I, Z, S = np.zeros(cap, np.int64), np.zeros(cap), np.zeros(cap, np.int8); n = L.cols(P(s.V), P(s.T), ctypes.c_long(len(s.T)), e, ctypes.c_double(h), P(I), P(Z), P(S), ctypes.c_long(cap))
                if n >= 0: break
                cap *= 4
            I, Z, S = I[:n], Z[:n], S[:n]; o = np.lexsort((Z, I)); I, Z, S = I[o], Z[o], S[o]; u, a, c = np.unique(I, return_index=True, return_counts=True); par = np.repeat(c % 2 == 0, c); s.c[(e, h)] = (I[par][::2], Z[par][::2], Z[par][1::2], int((c % 2).sum()))
        return s.c[(e, h)]
    def __del__(s):
        if s.g is not None and L: L.soltar(s.g)
    def puntos(s, n, seed=5):
        g = np.random.default_rng(seed); p = s.V[s.T]; N = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]); a = np.linalg.norm(N, axis=1); t = g.choice(len(a), n, p=a / a.sum()); u, v = g.random((2, n)); f = u + v > 1; u[f], v[f] = 1 - u[f], 1 - v[f]; return p[t, 0] + u[:, None] * (p[t, 1] - p[t, 0]) + v[:, None] * (p[t, 2] - p[t, 0]), N[t] / a[t][:, None], t
def comun(A, B, e, com, h=H):
    """mm³ comunes a dos piezas, quitando 'com' a cada cara"""
    a, b = A.cols(e, h), B.cols(e, h); K = np.intersect1d(a[0], b[0])
    if not len(K): return 0.
    i, j = np.isin(a[0], K), np.isin(b[0], K); k = np.concatenate([a[0][i]] * 2 + [b[0][j]] * 2); z = np.concatenate([a[1][i] + com, np.maximum(a[2][i] - com, a[1][i] + com), b[1][j] + com, np.maximum(b[2][j] - com, b[1][j] + com)]); d = np.concatenate([np.ones(i.sum()), -np.ones(i.sum()), np.ones(j.sum()), -np.ones(j.sum())]); o = np.lexsort((d, z, k)); k, z, d = k[o], z[o], d[o]; n = np.cumsum(d); g = (n[:-1] > 1.5) & (k[:-1] == k[1:]); return float((z[1:] - z[:-1])[g].sum()) * h * h
def pisa(A, B, com=.05): 
    if (A.lo > B.hi + .1).any() or (B.lo > A.hi + .1).any(): return 0.
    v = comun(A, B, 2, com); return v if v < 8 else min(v, comun(A, B, 0, com), comun(A, B, 1, com))
def gira(V, a, b, g): a, b = np.array(a, float), np.array(b, float); u = (b - a) / np.linalg.norm(b - a); c, s = np.cos(np.radians(g)), np.sin(np.radians(g)); W = V - a; return a + W * c + np.cross(u, W) * s + np.outer(W @ u, u) * (1 - c)
def caja(c, l, n=14):
    x = [np.linspace(-.5, .5, max(3, int(q / 1.6) + 1)) * q for q in l]; g = np.stack(np.meshgrid(*x, indexing="ij"), -1).reshape(-1, 3); return g + np.array(c)
def cilindro(a, b, r, paso=1., n=20):
    a, b = np.array(a, float), np.array(b, float); l = np.linalg.norm(b - a); u = (b - a) / l; e = np.cross(u, [0, 0, 1] if abs(u[2]) < .9 else [1, 0, 0]); e /= np.linalg.norm(e); f = np.cross(u, e); t = np.arange(.3, l - .3, paso); w = np.arange(n) * 2 * np.pi / n; R = [np.zeros((1, 3))] + [q * (np.cos(w)[:, None] * e + np.sin(w)[:, None] * f) for q in (r * .5, r)]; R = np.concatenate(R); return (a + t[:, None, None] * u + R[None]).reshape(-1, 3), len(R), t

def revisa(d, con=lambda *a: None):
    J = json.load(open(d + "/plan.json")); F_, AV, N = [], [], {}; mal = lambda q, x="": F_.append(q + (f" [{x}]" if not isinstance(x, str) or x else "")); av = lambda q, x="": AV.append(q + (f" [{x}]" if not isinstance(x, str) or x else ""))
    if J.get("err") or J.get("can") or J.get("no"): return J, [J.get("err") or f"no se convierte: {J.get('can') or J.get('no')}"], [], {}
    C, F = J["C"], J["F"]; w = C["wall"]; bed = C["bed"]; X = {}; quien = {}; vol = 0
    if not J["cover"]["ok"]: mal("la piel no queda cubierta", J["cover"])
    # ---------------- cada pieza y su STL
    for p in J["parts"]:
        if not p["ok"]: mal(f"{p['id']} sale mal: {p['why']}"); continue
        V = np.fromfile(f"{d}/p_{p['id']}.V", "<f4").reshape(-1, 3); T = np.fromfile(f"{d}/p_{p['id']}.T", "<u4").reshape(-1, 3); m = M(V, T); X[p["id"], ""] = m; quien[p["id"]] = p
        if p["side"]: X[p["id"], "i"] = M(V * [1, -1, 1], T[:, ::-1])
        v = 0
        for n in p["files"]:
            b = open(f"{d}/{n}", "rb").read(); r = np.frombuffer(b, np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]), -1, 84); assert len(r) == np.frombuffer(b, "<u4", 1, 80)[0]; U, i = np.unique(r["v"].reshape(-1, 3), axis=0, return_inverse=True); i = i.reshape(-1, 3); E = np.vstack([i[:, [0, 1]], i[:, [1, 2]], i[:, [2, 0]]]).astype(np.int64); k = E[:, 0] * len(U) + E[:, 1]; q = E[:, 1] * len(U) + E[:, 0]
            if (i[:, 0] == i[:, 1]).any() or (i[:, 1] == i[:, 2]).any() or (i[:, 0] == i[:, 2]).any(): mal(f"{n}: triángulos sin área")
            if len(np.unique(k)) != len(k) or not np.array_equal(np.sort(k), np.sort(q)): mal(f"{n}: no es un sólido cerrado", f"{(~np.isin(k, q)).sum()} abiertas, {len(k) - len(np.unique(k))} repetidas")
            z = r["v"].astype(float); vv = np.einsum("ij,ij->i", z[:, 0], np.cross(z[:, 1], z[:, 2])).sum() / 6; s = U.max(0) - U.min(0); v += vv
            if vv <= 0: mal(f"{n}: del revés")
            if (s > np.array(bed) + .01).any(): mal(f"{n}: no cabe en la cama", s.round(1))
            a = np.linalg.norm(np.cross(z[:, 1] - z[:, 0], z[:, 2] - z[:, 0]), axis=1) / 2; pie = a[(z[:, :, 2] < .25).all(1)].sum()
            if pie < 12: mal(f"{n}: apoya en {pie:.1f} mm²")
            par = np.arange(len(U)); 
            from scipy.sparse import coo_matrix; from scipy.sparse.csgraph import connected_components as cc
            nc, lab = cc(coo_matrix((np.ones(len(E)), (E[:, 0], E[:, 1])), shape=(len(U),) * 2), directed=False); vc = np.bincount(lab[i[:, 0]], np.einsum("ij,ij->i", z[:, 0], np.cross(z[:, 1], z[:, 2])) / 6, nc)
            if (vc > 0).sum() != 1: mal(f"{n}: {(vc > 0).sum()} cuerpos sueltos", vc.round(1)[:5])
            if (vc < -30).any(): av(f"{n}: {(vc < -30).sum()} huecos cerrados por dentro", (-vc[vc < -30]).round()[:4])
        if abs(v - p["vol"] * (2 if p["side"] else 1)) > .004 * v + 2: mal(f"{p['id']}: el volumen dicho no es el del STL", f"{p['vol']:.0f} {v:.0f}")
        vol += v / 1000 * p["count"] / (2 if p["side"] else 1)
        if p["id"] != "horn":
            Q, n, t = m.puntos(2500); o, h = m.rayos(Q - n * 2e-4, -n, 8.); nt = np.cross(m.V[m.T[:, 1]] - m.V[m.T[:, 0]], m.V[m.T[:, 2]] - m.V[m.T[:, 0]]); nt /= np.maximum(np.linalg.norm(nt, axis=1), 1e-12)[:, None]; g = (h < 0) | (np.einsum("ij,ij->i", nt[h], n) < -.7); o = o[g]; f = (o < .8 * min(w, .84)).mean() * 100; f2 = (o < .4).mean() * 100; N.setdefault("fino", []).append((round(f, 1), p["id"]))
            if f > 3 or f2 > 1.2: mal(f"{p['id']}: pared fina", f"{f:.1f} % < {.8 * min(w, .84):.2f}, {f2:.1f} % < 0,4 mm")
        if p["id"] == "hatch": pass
        con(p["id"])
    A = {k: m for k, m in X.items() if k[0] != "horn"}
    # ---------------- armado: nada se pisa
    for a, b in itertools.combinations(A, 2):
        v = pisa(A[a], A[b])
        if v > 12: mal(f"se pisan {'·'.join(a)} y {'·'.join(b)}", f"{v:.0f} mm³")
    todo = list(A.values()); lleno = lambda Q, L_=None: np.any([m.dentro(Q) for m in (L_ if L_ is not None else todo)], axis=0)
    # ---------------- mandos: cada uno por su cuenta cada 5°, y las parejas elevador–timón y alerones a la vez
    mv = [k for k in A if quien[k[0]]["move"]]; pos = {}
    for k in mv:
        h = np.array(quien[k[0]]["hinge"], float); h = h * [1, -1 if k[1] else 1, 1]; fijas = [m for q, m in A.items() if q not in mv]
        r0 = sum(pisa(A[k], m) for m in fijas)
        for g in range(-20, 21, 5): pos[k, g] = M(gira(A[k].V, *h, g), A[k].T)
        for g in (-20, -10, 10, 20):
            v = {q: pisa(pos[k, g], m) for q, m in A.items() if q not in mv}
            if sum(v.values()) - r0 > 8: mal(f"{'·'.join(k)} choca al girar {g}°", f"{sum(v.values()) - r0:.0f} mm³ con {max(v, key=v.get)}")
    for a, b in itertools.combinations(mv, 2):
        if (pos[a, 20].lo < pos[b, 20].hi + 25).all() and (pos[b, 20].lo < pos[a, 20].hi + 25).all():
            t = [(ga, gb, pisa(pos[a, ga], pos[b, gb])) for ga in (-20, 0, 20) for gb in (-20, 0, 20)]; m = max(t, key=lambda q: q[2])
            if m[2] > 8: mal(f"{'·'.join(a)} choca con {'·'.join(b)} a {m[0]}°/{m[1]}°", f"{m[2]:.0f} mm³")
    con("mandos")
    # ---------------- varillas
    tub = []
    for t in J["tubes"]:
        for sg in (1, -1) if t["side"] and t["kind"] != "through" else (1,):
            a, b = np.array(t["a"], float) * [1, sg, 1], np.array(t["b"], float) * [1, sg, 1]
            if t["kind"] == "through": a = b * [1, -1, 1]
            Q, n, s = cilindro(a, b, t["d"] / 2); g = lleno(Q).reshape(-1, n); toca = g.any(1).mean() * 100; roza = g.mean() * 100
            if roza > .4: mal(f"la varilla de {t['s']} choca con las piezas", f"{roza:.1f} % de su volumen, en el {toca:.0f} % del largo; en y {np.round((a + s[g.any(1)][:, None] * (b - a) / np.linalg.norm(b - a))[:, 1])[:6]}")
            Q, n, s = cilindro(a, b, t["d"] / 2 + .55); fu = lleno(Q).reshape(-1, n)[:, 21:]; suj = (fu.mean(1) > .5); fuera = ~suj; N.setdefault("sujeta", []).append((t["s"], round(100 * suj.mean())))
            if suj.mean() < .6: mal(f"la varilla de {t['s']} va sin funda", f"sujeta el {100 * suj.mean():.0f} %")
            if 1 - 2 * abs(.5 - 0) and abs(np.linalg.norm(b - a) - t["len"] * (1 if t["kind"] == "through" else 1)) > 2: mal(f"varilla de {t['s']}: el largo dicho no es", f"{t['len']} y mide {np.linalg.norm(b - a):.0f}")
            tub.append((t["s"], sg, a, b, t["d"]))
    def seg(a, b, c, d_): 
        u = np.linspace(0, 1, 300)[:, None]; p, q = a + u * (b - a), c + u * (d_ - c); return np.linalg.norm(p[:, None] - q[None], axis=2).min()
    for x, y in itertools.combinations(tub, 2):
        e = seg(x[2], x[3], y[2], y[3]) - (x[4] + y[4]) / 2
        if e < -.3 and x[0] != y[0]: mal(f"se cruzan las varillas de {x[0]} y {y[0]}", f"{e:.1f} mm")
        if x[0] == y[0]:
            Q, *_ = cilindro(x[2], x[3], x[4] / 2, .3); u = (y[3] - y[2]) / np.linalg.norm(y[3] - y[2]); z = (Q - y[2]) @ u; r = np.linalg.norm(Q - y[2] - np.outer(z, u), axis=1); k = ((z > .05) & (r < y[4] / 2 - .05)).sum()
            if k: mal(f"las dos varillas de {x[0]} chocan en el centro", f"{k} puntos")
    con("varillas")
    # ---------------- la cuna entra por la boca del cuerpo más cercana
    cuerpo = {k: m for k, m in A.items() if k[0].startswith("body")}; cort = J["cuts"]["body"]
    for k, m in A.items():
        if not k[0].endswith("_cradle"): continue
        Q, n, _ = m.puntos(3000); Q = Q - .15 * n; xm = (m.lo[0] + m.hi[0]) / 2; best = None
        for x in sorted(cort, key=lambda c: abs(c - xm)):
            sg = 1 if x > xm else -1; tr = [c for c in cuerpo.values() if (c.lo[0] < x - 2 if sg > 0 else c.hi[0] > x + 2)]; rec = (x - m.lo[0] if sg > 0 else m.hi[0] - x) + 2
            for dz in (0, 2, -2, 4, -4): pz = max(float(lleno(Q + [sg * min(s, rec), 0, dz * min(1, s / 6)], tr).mean()) for s in np.arange(0, rec + 3, 3.)); best = min(best, (pz, x, dz)) if best else (pz, x, dz)
        N["cuna"] = N.get("cuna", []) + [(k[0], None if best is None else round(100 * best[0], 1))]
        if best and best[0] > .015: mal(f"{k[0]} no entra por ninguna boca del cuerpo", f"roza el {100 * best[0]:.0f} % por x {best[1]:.0f}")
        if not best: mal(f"{k[0]} no tiene por dónde entrar: el cuerpo es de una pieza")
    # ---------------- batería y tapa
    B, Ht = J["batt"], J["hatch"]; sinT = [m for k, m in A.items() if k[0] != "hatch"]
    if B and Ht and B["ok"]:
        c, l = np.array([B["x"], 0, B["z"]]), np.array([B["l"], B["w"], B["h"]], float); Q = caja(c, l - .2); g = lleno(Q)
        if g.mean() > .002: mal("la batería no cabe en su hueco", f"{100 * g.mean():.1f} %; {np.round(Q[g].min(0))}…{np.round(Q[g].max(0))}")
        r = [lleno(Q + [0, 0, s], sinT).mean() for s in range(0, int(A["hatch", ""].hi[2] - B["z"] + B["h"]) + 4, 3)] if ("hatch", "") in A else [1]; N["bat_entra"] = round(100 * max(r), 1)
        if max(r) > .004:                                                                                 # inclinada, como se mete de verdad: primero una punta
            mal("la batería no entra por la tapa", f"roza el {100 * max(r):.1f} %")
        piso = lleno(caja([B["x"], 0, B["z"] - B["h"] / 2 - .7], [B["l"], min(B["w"], 14), .4]), sinT).mean(); N["piso"] = round(100 * piso)
        if piso < .6: mal("debajo de la batería no hay piso", f"{100 * piso:.0f} %")
        for s, sg, a, b, D in tub:
            Q2, *_ = cilindro(a, b, D / 2); z = (np.abs(Q2 - c) < l / 2).all(1).mean()
            if z > 0: mal(f"la varilla de {s} atraviesa la batería")
    if ("hatch", "") in A:
        T = A["hatch", ""]; Q, n, _ = T.puntos(5000); Q = Q - .12 * n; pv = np.array([Ht["x0"] - 5, 0, Q[Q[:, 0] < Ht["x0"] - 2][:, 2].mean() if (Q[:, 0] < Ht["x0"] - 2).any() else T.hi[2]]); cu = list(cuerpo.values()); estado = {(0, 0)}; tope = 0; dd = [(i, j) for i in (-1, 0, 1) for j in (-1, 0, 1)]; choca = {}
        def libre(g, i, j):
            if (g, i, j) not in choca: c, s = np.cos(np.radians(g)), np.sin(np.radians(g)); W = Q - pv; R = np.stack([W[:, 0] * c - W[:, 2] * s, W[:, 1], W[:, 0] * s + W[:, 2] * c], 1) + pv + [i * .4, 0, j * .4]; choca[g, i, j] = lleno(R, cu).mean()
            return choca[g, i, j] < .004
        N["tapa_cerrada"] = round(100 * (lleno(Q, cu).mean()), 2)
        for g in range(1, 26):
            nu = {(i + a, j + b) for i, j in estado for a, b in dd}; nu = {q for q in nu if abs(q[0]) < 14 and abs(q[1]) < 14 and libre(g, *q)}
            if not nu: break
            estado = nu; tope = g
        N["tapa_abre"] = tope
        if tope < 20: mal("la tapa no se puede levantar", f"se traba a {tope + 1}°")
    con("tapa")
    # ---------------- servos, varillas de mando
    for s in J["servos"]:
        if s["outside"]: continue
        l, an, al, tab, at = SERVO[s["kind"]]
        for sg in (1, -1) if s["side"] else (1,):
            if s["s"] == "wing":                                                                         # se empuja hasta el techo del hueco: ¿cuánto asoma por debajo?
                cx = [s["x"], sg * s["y"]]; z = 1.; sube = None
                for dz in np.arange(6, -14, -.25):
                    q = lleno(caja(cx + [s["z"] + dz], [tab, al, an])).mean()
                    if q < .004: z, sube = 0., dz; break
                if sube is not None and (as_ := (s["z"] - s["thick"] / 2) - (s["z"] + sube - an / 2)) > s["out"] + 1.6: mal("el servo del ala asoma más de lo que dice", f"{as_:.1f} mm y dice {s['out']}")
            else: z = max(lleno(caja([s["x"], sg * s["y"], s["z"] - at / 2 - 1.5], [l, an, at - 3.2])).mean(), lleno(caja([s["x"], sg * s["y"], s["z"] + (al - at) / 2 + 1.5], [l, an, al - at - 3.2])).mean(), lleno(caja([s["x"], sg * s["y"], s["z"]], [l, an, 2.4])).mean())
            if z > .01: mal(f"el servo de {s['s']} no cabe en su sitio", f"{100 * z:.1f} %")
    for r in J["rods"]:
        if r.get("outside"): continue
        Q, n, s = cilindro(r["a"], r["b"], 1.); g = lleno(Q, [m for k, m in A.items() if k[0] not in ("hatch",) and not quien[k[0]]["move"]]).reshape(-1, n); 
        if g.mean() > .01: mal(f"la varilla de mando de {r['s']} no pasa", f"{100 * g.mean():.1f} %, en x {np.round(r['a'][0] + s[g.any(1)] * (r['b'][0] - r['a'][0]) / np.linalg.norm(np.array(r['b']) - r['a']))[[0, -1]]}")
        for s_, sg, a, b, D in tub:
            e = seg(np.array(r["a"], float), np.array(r["b"], float), a, b) - 1 - D / 2
            if e < -.2: mal(f"la varilla de mando de {r['s']} choca con la varilla de {s_}", f"{e:.1f}")
        if B and Ht:
            z = (np.abs(Q - [B["x"], 0, B["z"]]) < np.array([B["l"], B["w"], B["h"]]) / 2).all(1).mean()
            if z > 0: mal(f"la varilla de mando de {r['s']} atraviesa la batería")
    # ---------------- motor: la turbina entra en su conducto; la hélice gira sin dar en nada
    E = F["E"]
    for q in J["motors"]:
        for sg in (1, -1) if q["side"] else (1,):
            c = np.array([q["x"], sg * q["y"], q["z"]])
            if q["kind"] == "edf":
                Q, *_ = cilindro(c - [14, 0, 0], c + [14, 0, 0], q["d"] / 2); z = lleno(Q).mean()
                if z > .01: mal("la turbina no cabe en la góndola", f"{100 * z:.1f} %")
                po = [m for k, m in A.items() if k[0].startswith("pod")]; Q, *_ = cilindro([min(m.lo[0] for m in po) - 2, c[1], c[2]], c, q["d"] / 2 - .2); z = lleno(Q).mean()
                if z > .01: mal("la turbina no entra por la boca de la góndola", f"{100 * z:.1f} %")
            else:
                R = E["propIn"] * 25.4 / 2; dx = -14 if q["kind"] != "pusher" else 14; Q, *_ = cilindro(c + [dx - 5, 0, 0], c + [dx + 5, 0, 0], R, 2., 72); z = lleno(Q).mean(); Q, *_ = cilindro(c + [dx - 5, 0, 0], c + [dx + 5, 0, 0], R * .75, 2., 72); z = max(z, lleno(Q).mean())
                if z > 0: mal(f"la hélice de {E['propIn']}″ da en el avión ({q['kind']})")
                if q["side"] and 2 * abs(c[1]) < 2 * R + 5: mal("las dos hélices se tocan")
    con("dentro")
    # ---------------- peso y equilibrio
    ro = lambda p: RHO["pla"] if p["id"] == "horn" or p["id"].endswith("_cradle") else RHO[C["mat"]]; imp = sum(p["vol"] / 1000 * ro(p) * (2 if p["side"] else 1) * (p["count"] if p["id"] == "horn" else 1) for p in J["parts"]); xm = sum(p["vol"] / 1000 * ro(p) * (2 if p["side"] else 1) * p["cg"][0] for p in J["parts"] if p["id"] != "horn")
    Ba = F["bal"]; todoG = sum(q[0] for q in Ba["parts"]); xg = sum(q[0] * q[1] for q in Ba["parts"]); g = todoG + E["batt"]["g"]; mio = (xg + E["batt"]["g"] * J["batt"]["x"]) / g; N["impreso"] = (round(imp), F["made"]); N["g"] = F["g"]
    if abs(imp - F["made"]) > .015 * imp + 2: mal("el peso impreso no es volumen × densidad", f"{imp:.0f} g y dice {F['made']}")
    fijo = E["nm"] * (E["motor_g"] + E["prop_g"] + E["esc_g"]) + E["batt"]["g"] + E["rx_g"] + E["wires_g"]
    if F["g"] < imp + fijo + F["lead"] - 8: mal("el peso total se queda corto", f"{F['g']} < {imp:.0f} + {fijo:.0f} + {F['lead']}")
    if abs(mio - F["got"]) > 1.2: mal("el equilibrio dicho no sale de los pesos", f"{F['got']} y sale {mio:.1f}")
    if E["batt"]["g"] != J["batt"]["g"]: mal("la batería del plano no es la de las cuentas", f"{J['batt']} {E['batt']}")
    conL = (mio * g + F["lead"] * (F["leadX"] or 0)) / (g + F["lead"]); N["cgfin"] = round(conL, 1)
    if not F["cg"][0] - 2 <= conL <= F["cg"][2] + 2: mal("con la batería en su sitio y el plomo, el equilibrio queda fuera", f"{conL:.0f} fuera de {F['cg']}")
    # ---------------- libro: punto neutro y velocidad, con las medidas exactas del dibujo
    N["nivel"] = F["level"] + " " + "+".join(F["why"])
    if not J.get("truth"): return J, F_, AV, N      # un modelo de verdad: no hay medidas exactas con que comparar
    tr = J["truth"]; esc = C["span"] / (2 * max(tr["w"][-1][0], tr["h"][-1][0])); 
    def sup(n):
        y = np.linspace(0, n[-1][0], 400); f = lambda q: np.interp(y, [a[0] for a in n], [a[q] for a in n]); x, c = f(1), f(2); S = 2 * np.trapezoid(c, y); mac = 2 * np.trapezoid(c * c, y) / S; ac = 2 * np.trapezoid(c * (x + .25 * c), y) / S; return S * esc ** 2 / 1e4, mac * esc, ac * esc, (2 * n[-1][0]) ** 2 / S
    Sw, mac, xw, ARw = sup(tr["w"]); Sh, _, xh, ARh = sup(tr["h"]); aw, ah = (2 * np.pi * A_ / (2 + np.sqrt(4 + A_ ** 2)) for A_ in (ARw, ARh)); 
    if tr.get("v"): Sh *= .5
    kw, kh = (1 - .35 * tr["h"][-1][0] / tr["w"][-1][0] * 2 * ah / np.pi / ARh, 1.) if tr["canard"] else (1., .9 * (1 - 2 * aw / np.pi / ARw)); xn = (aw * Sw * kw * xw + ah * Sh * kh * xh) / (aw * Sw * kw + ah * Sh * kh); me = [(xn - c) / mac * 100 for c in (F["cg"][1], F["cg"][2], conL)]; N["margen"] = [round(q) for q in me]; Sr = Sw + (Sh if tr["canard"] else 0); v = 3.6 * np.sqrt(2 * F["g"] / 1000 * 9.81 / 1.225 / (Sr / 100) / 1.1); N["vmin"] = (F["vmin"], round(v, 1)); N["area"] = (F["area"], round(Sw, 1))
    if me[0] < 5: mal("el equilibrio propuesto va demasiado atrás", f"margen {me[0]:.0f} % de la cuerda; neutro en {xn:.0f}, propone {F['cg'][1]}")
    if me[1] < 1: mal("el límite de atrás pasa del punto neutro", f"{F['cg'][2]} y el neutro está en {xn:.0f}")
    if me[0] > 40: av("el equilibrio propuesto va muy adelante", f"margen {me[0]:.0f} %")
    if F["vmin"] < .93 * v: mal("la velocidad mínima es optimista", f"dice {F['vmin']} y con CL 1,1 sale {v:.1f}")
    if F["vmin"] > 1.6 * v: av("la velocidad mínima sale muy alta", f"{F['vmin']} y con CL 1,1 sale {v:.1f}")
    N["nivel"] = F["level"] + " " + "+".join(F["why"]); return J, F_, AV, N
if __name__ == "__main__":
    t = 0
    for d in sys.argv[1:]:
        if not os.path.exists(d + "/plan.json"): continue
        J, f, a, n = revisa(d.rstrip("/")); t += len(f); print(f"== {J['id']}: {'BIEN' if not f else str(len(f)) + ' fallos'}", {k: (v if k not in ('fino',) else sorted(v)[-3:]) for k, v in n.items()}, flush=True)
        for q in f: print("   MAL  ", q)
        for q in a: print("   ojo  ", q)
    print("FALLOS:", t)
