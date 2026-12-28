"""Taller de doblado: las alas de foam_wing.py (piel ligera, dos conchas, reflex, maciza y KFm ligera) y los largueros de varilla.

foam_fold.py pone la maquinaria (cadenas de franjas, uniones, pasos); aquí sólo está lo propio de estas alas:
- `skin`: la lámina entera o cada concha, en franjas; el papel del borde de ataque envuelve la tira en seis franjas finas; la cuña de atrás se
  dibuja con franjas cada vez más finas (la espuma de verdad se lija en rampa).
- `upright`: lo que va de canto entre las dos caras (alma, larguerillo, tira del borde de ataque, frente de un mando), y `low`, la cara de abajo de un mando.
- `te_joint`, `low_joints`: pegados que no salen solos del contacto. `rods`: las varillas Ø3 que los planos mandan comprar.
"""
import math, re

import numpy as np

from mech3d import foamboard as fb, foam_wing as fw

ROLES = ("skin", "top", "nose", "web", "rear", "low", "front", "step", "dbl")
SMOOTH = "Cuando enfríe, alisa con lija fina la orilla de atrás de la cara de arriba: que no quede escalón."
STIFF = 30.0                                                 # mm por radián (el de foam_fold, 8, deja que las franjas de un delta hagan zigzag sin ganar nada)
NOSE_X = (0.45, 0.1)                                         # dónde se parte el papel del borde de ataque (fracción de la tira)
HOW = {
    "le": "Quita la espuma de la tira rayada y deja el papel de fuera: con él se envuelve la tira del borde de ataque.",
    "wrap": "El papel suelto abraza la tira del borde de ataque, ya lijada redonda.",
    "over": "Pasa la cara de arriba por encima del alma y las costillas hasta que apoye.",
    "roll": "Aquí la pieza se curva sola ({a}°): con el papel de dentro ya quitado, rueda la plancha sobre el canto de la mesa. No se corta.",
    "bend": "Aquí la pieza sólo se curva ({a}°), sin cortar. En el dibujo la curva se reparte en franjas.",
    "relief": "Corte de alivio (línea azul): corta la espuma sin llegar al papel de fuera y curva {a}°.",
}


def split_id(pid):
    """«wing2_rear_1_2» → ('rear', 1, 2): papel, tramo y nº de mando de una pieza de estas alas."""
    m = re.search(r"(?:^|_)(web|nose|rear|low|front)_(\d+)(?:_(\d+))?$", pid)
    return (m[1], int(m[2]), int(m[3] or 0)) if m else None


def parts_of(wc, tramos, parts, kind):
    """[(pieza, papel, y0, y1)] de las piezas de un tramo que no vienen en `wc.tr` (alma, tiras, cara de abajo de los mandos)."""
    out = []
    for p in parts:
        q = split_id(p.id) if getattr(p, "role", None) in ("web", "nose", "rear", "low", "front") and (getattr(p, "wing", kind) or kind) == kind else None
        if q and q[1] <= len(tramos):
            out.append((p, p.role, *tramos[q[1] - 1][:2]))
    return out


def rib_frame(wc, y):
    """Estación y contorno local → avión de una costilla clásica (en v3 ya traen su sólido)."""
    return min(max(y, 0.0), wc.L)


# ------------------------------------------------------------------------------------------------------------ pieles
def skin(ff, pc, wc, y0, y1, role, two):
    p, t = pc.p, pc.t
    fr = fb.Frame(wc, y0, y1)
    ym, lo = 0.5 * (y0 + y1), p.lo0
    # (un mando que empieza justo en la unión de dos tramos es del tramo de al lado: la sección se mira un pelo hacia dentro)
    edge = lambda y: any(abs(y - q) < 0.05 for c in wc.ctrls for q in (c["sa"], c["sb"]))
    S = {y: fw.section(wc, y + (0.06 * e if edge(y) else 0.0), fr.cosL) for y, e in ((y0, 1), (ym, 0), (y1, -1))}
    D = [fw.section(wc, y, fr.cosL) for y in fw._stations(wc, y0, y1)]
    low, top = role == "skin", role == "top" or not two
    a0 = {y: fr.a(y, 0.0) for y in S}
    v_of = lambda s, x, sg: float(fb._v_low(s, x) if sg < 0 else fb._v_up(s, x))
    dev = lambda y, x, sg: np.array([a0[y] + x * fr.e[0], v_of(S[y], x, sg)]) - lo
    z_of = lambda s, x, sg: np.interp(x, s["g"], s["up" if sg > 0 else "zl"])
    peel = wc.foam["wing_opts"]["peel"]
    wid = min(s["c"] for s in S.values())
    fx = max(s["xn"] / s["c"] for s in S.values())
    rel = fw._relief(wc, ym, fr.cosL)
    hinged = [c for c in wc.ctrls if c["sb"] > y0 + 1 and c["sa"] < y1 - 1]
    wedge = [c for c in hinged if fw.ctl(wc, 0.5 * (max(c["sa"], y0) + min(c["sb"], y1)), c)]      # mandos en cuña: salen de la cara de arriba
    ends = [(min(max(y, y0), y1), c) for c in wedge for y in (c["sa"], c["sb"])]
    hinge_uv = [np.array([fr.a(y, x), float(fb._v_up(fw.section(wc, y, fr.cosL), x))]) - lo for y, c in ends for x in [wc.hinge_at(c, y) * wc.chord(y)]]
    ahead = lambda A, B: all((B - A)[0] * (h - A)[1] - (B - A)[1] * (h - A)[0] < -3.0 * np.hypot(*(B - A)) for h in hinge_uv)      # ¿pasa la recta A→B 3 mm por delante de todas las bisagras?
    spo = [(c["hinge"] - 0.012, c["hinge"] + 0.162) for c in wc.spoilers if c["sb"] > y0 + 1 and c["sa"] < y1 - 1]

    def nodes(sg):
        """Líneas donde se parte una cara, de delante a atrás: [(x(sección), clase)] sin los dos extremos."""
        key = "up" if sg > 0 else "zl"
        g = np.unique(0.5 * (1 - np.cos(np.linspace(0, np.pi, 161))))
        cur = [(g, g * s["c"], np.interp(g * s["c"], s["g"], s[key])) for s in S.values()]
        if sg > 0:
            end = min([max(s["x_te"] / s["c"] for s in D)] + [wc.hinge_at(c, y) for c in wedge for y in S])
        else:
            end = min([s["x_be"] / s["c"] for s in S.values()] + [wc.hinge_at(c, y) for c in hinged for y in S])
        cut = [f for f, side in rel if side == sg]
        N = [(lambda s, f=f: f * s["c"], "score" if k else "curve", k) for f, k in ff._breaks(cur, cut, end, wid, fmin=fx)]
        N = [n for n in N if n[2] or not any(a < n[0](S[ym]) / S[ym]["c"] < b for a, b in spo and sg > 0 and spo or [])]
        if sg > 0 and wedge:                                 # detrás de la bisagra no puede ir ninguna línea: una más, justo delante, para que la última franja no salga tan ancha
            f = end - 13.0 / wid
            if f > max([n[0](S[ym]) / S[ym]["c"] for n in N] + [fx]) + 0.1 and not any(a < f < b for a, b in spo) and ahead(dev(y0, f * S[y0]["c"], 1), dev(y1, f * S[y1]["c"], 1)):
                N.append((lambda s, f=f: f * s["c"], "curve", 0))
        if sg > 0:                                           # una línea pegada al canto de atrás dejaría una astilla
            free = lambda f: all(abs(f(s) - s["x_te"]) > 2.5 for s in D)
            for n in [n for n in N if n[1] != "score" and not free(n[0])]:
                N.remove(n)
                f = next((f for e in (2, -2, 4, -4, 6) for f in [lambda s, e=e, g_=n[0]: g_(s) + e] if free(f)), None) if n[2] else None
                if f:
                    N.append((f, *n[1:]))
        N.sort(key=lambda n: (n[0](S[ym])))
        out = []
        last = lambda s: end * s["c"]
        for n in N:                                          # nada de franjas de menos de 4 mm ni líneas que se crucen
            f = lambda n_, a: all(n_[0](s) - a(s) > 4.0 for s in S.values())
            if not f(n, out[-1][0] if out else (lambda s: s["xn"])):
                if not (n[2] and out and not out[-1][2]) or not f(n, out[-2][0] if len(out) > 1 else (lambda s: s["xn"])):
                    continue
                out.pop()
            if n[2] and n[1] == "score" or all(last(s) - n[0](s) > (4.0 if sg > 0 and not wedge else 12.0) for s in S.values()):
                out.append(n)
        return [n[:2] for n in out], end
    # nudos del recorrido: extradós de atrás a delante · papel de delante · intradós de delante a atrás
    X, eu = [], 1.0                                          # (x(s), lado, clase, order, cómo)
    xn = lambda s: s["xn"]
    if top:
        U, eu = nodes(1)
        X += [((lambda s: s["x_te"]), 1, None, 0, "")] + [(n[0], 1, n[1], 4, "relief" if n[1] == "score" else "roll") for n in U[::-1]]
        X.append((xn, 1, "bfold" if low else None, 2, "over"))
    if low and top:
        X += [((lambda s, f=f: f * s["xn"]), 1, "curve", 2, "wrap") for f in NOSE_X] + [((lambda s: 0.0), 1, "curve", 2, "wrap")]
        X += [((lambda s, f=f: f * s["xn"]), -1, "curve", 1, "wrap") for f in NOSE_X[::-1]]
    el = 1.0
    if low:
        X.append((xn, -1, "bfold" if top else None, 1, "le"))
        L_, el = nodes(-1)
        X += [(n[0], -1, n[1], 3, "relief" if n[1] == "score" else "roll") for n in L_] + [((lambda s: s["x_be"]), -1, None, 0, "")]
    strips = [(a, b) for a, b in zip(X[:-1], X[1:])]
    wing = [a[1] > 0 if a[1] == b[1] else False for a, b in strips]      # ¿es del extradós?
    paper = [low and top and max(a[0](S[ym]), b[0](S[ym])) <= S[ym]["xn"] + 1e-6 for a, b in strips]
    sm = S[ym]
    P = np.array([[n[0](sm) * fr.cosL, float(z_of(sm, n[0](sm), n[1]))] for n in X])
    if top and sm["x_te"] < X[1][0](sm) + 3:                 # (a media ala ya hay mando: el rumbo de lo de detrás se mira en el perfil)
        x = min(X[1][0](sm) + 0.04 * sm["c"], sm["c"])
        P[0] = [x * fr.cosL, float(z_of(sm, x, 1))]
    ph = np.unwrap(np.arctan2(*np.diff(P, axis=0).T[::-1]))
    turns = np.degrees(np.diff(ph))
    xs = float(wc.spar_x(ym, y0, y1)) if low else 0.3 * sm["c"]
    sg0 = -1 if low else 1
    root0 = next(i for i, (a, b) in enumerate(strips) if not paper[i] and a[1] == b[1] == sg0 and min(a[0](sm), b[0](sm)) - 1e-6 <= xs <= max(a[0](sm), b[0](sm)) + 1e-6)

    def chain(diag):
        L, R, root = [], [], 0
        for i, (a, b) in enumerate(strips):
            if i:
                n = strips[i][0]
                L.append(ff._line(dev(y0, n[0](S[y0]), n[1]), dev(y1, n[0](S[y1]), n[1]), float(turns[i - 1]), n[2], n[3], n[4]))
            if i == root0:
                root = len(R)
            wide = abs(b[0](sm) - a[0](sm)) > 14 and not paper[i] and not (wing[i] and any(u * sm["c"] < max(a[0](sm), b[0](sm)) and min(a[0](sm), b[0](sm)) < v * sm["c"] for u, v in spo))
            aim = None
            if diag and wide and wing[i] and a[2] is None and wedge:      # (en la franja de atrás, por delante de los dos extremos de la bisagra de cada mando; si no hay sitio, sin diagonal)
                A0, x1 = dev(y0, b[0](S[y0]), 1), min(eu * S[y1]["c"], a[0](S[y1])) - 3.0
                while aim is None and x1 > b[0](S[y1]) + 6:
                    e = dev(y1, x1, 1) - A0
                    if ahead(A0, A0 + e):
                        aim = x1
                    x1 -= 2.0
                wide = aim is not None
            if diag and wide:                                # un pliegue en diagonal: así la lámina también toma la torsión
                fwd, aft = (b, a) if wing[i] else (a, b)
                tail = aft[2] is None
                xa = lambda s: max(aft[0](s) - (1.2 if wing[i] else 0.0), fwd[0](s) + 6)      # (sin acabar justo en la otra línea: dejaría una astilla)
                if aim is not None:
                    xa = lambda s, x1=aim: x1
                if tail and not wing[i]:                     # (sin pasar por el mando ni por la cuña del borde de fuga)
                    xa = lambda s: max(fwd[0](s) + 6, min(el * s["c"], 0.5 * (s["xf"] + s["x_be"]) if s["x_be"] - s["xf"] > 5 else s["x_be"]) - (3.0 if hinged else 0.0))
                L.append(ff._line(dev(y0, fwd[0](S[y0]), fwd[1]), dev(y1, xa(S[y1]), fwd[1]), 0.0, "curve", 4 if wing[i] else 3, "roll"))
                R += [(i, 2), (i, 1)] if wing[i] else [(i, 1), (i, 2)]
            else:
                R.append((i, 0))
        corr = []
        for k, (i, half) in enumerate(R):
            a, b = strips[i]
            fwd, aft = (b, a) if wing[i] or a[0](sm) > b[0](sm) else (a, b)
            sg = fwd[1] if fwd[0](sm) > 0 else aft[1]
            Pl, Q, w_ = [], [], []
            for n, y in enumerate(S):
                s = S[y]
                x0, x1 = fwd[0](s), aft[0](s)
                te = aft[2] is None
                if te and x1 < x0 + 3:                       # aquí la pieza acaba antes: la franja no llega
                    continue
                k0, k1 = (0.0, 1.0) if not half else (0.0, 0.5 * n) if half == 1 else (0.5 * n, 1.0)
                x = x0 + (x1 - x0) * (np.linspace(k0, k1, 3) if k1 > k0 else np.array([k0]))
                for x_ in x:
                    Pl.append([a0[y] + x_ * fr.e[0] - lo[0], v_of(s, x_, sg) - lo[1], 0.0])
                Q += list(ff._worldn(wc, y, x, z_of(s, x, sg), ym))
                w_ += [0.35 if paper[i] else 1.0] * len(x)
                if te and k1 >= 1:
                    w_[-1] = 2.0
            if len(Pl):
                corr.append((k, np.array(Pl), np.array(Q) * (1, -1, 1), np.array(w_)))
        for ln in L:
            ln["ang0"] = ln["ang"]
        return ff.Chain(ff._contours(p), L, root), corr, R

    def off(ch, M, corr):
        """Error (mm) en la espuma y en el borde de atrás."""
        T = [M @ q for q in ch.mats()]
        r = [(np.linalg.norm(c[1] @ T[c[0]][:3, :3].T + T[c[0]][:3, 3] - c[2], axis=1), c[3]) for c in corr]
        return max(float(e[w > 0.5].max(initial=0.0)) for e, w in r), max(float(e[w > 1.5].max(initial=0.0)) for e, w in r)
    ch, corr, R = chain(False)
    ML, _ = ch.fit(corr, stiff=STIFF)
    pc.err, te = off(ch, ML, corr)
    if pc.err > 1.0 or te > 0.7:
        c2 = chain(True)
        M2, _ = c2[0].fit(c2[1], it=12, stiff=STIFF)
        e2, te2 = off(c2[0], M2, c2[1])
        for k in (3.0, 6.0):
            if te2 <= 0.8:
                break
            M2, _ = c2[0].fit([(*c[:3], np.where(c[3] > 1.5, k, c[3])) for c in c2[1]], it=12, stiff=STIFF)
            e2, te2 = off(c2[0], M2, c2[1])
        if (max(te2, 0.8), e2) < (max(te, 0.8), pc.err):
            (ch, corr, R), ML, pc.err, te = c2, M2, e2, te2
    if pc.err > 1.6:                                         # en un ala que se afina mucho el plano no casa del todo: el error se reparte en vez de irse a una esquina
        w0 = [c[3] for c in corr]
        W_, best = [w.copy() for w in w0], (pc.err, ML, [ln["ang"] for ln in ch.lines])
        idle = 0
        while idle < 5:                                      # (hasta cinco vueltas sin mejorar)
            idle += 1
            T = [ML @ q for q in ch.mats()]
            E = [np.linalg.norm(c[1] @ T[c[0]][:3, :3].T + T[c[0]][:3, 3] - c[2], axis=1) for c in corr]
            far = max(float(e[w > 0.5].max(initial=0.0)) for e, w in zip(E, w0))
            W_ = [np.where(w > 0.5, v * (0.45 + e / far), v) for v, e, w in zip(W_, E, w0)]
            k = np.mean(np.concatenate([v[w > 0.5] for v, w in zip(W_, w0)]))
            W_ = [np.where(w > 0.5, v / k, v) for v, w in zip(W_, w0)]
            ML, _ = ch.fit([(*c[:3], v) for c, v in zip(corr, W_)], it=3, M=ML, base=[ln["ang0"] for ln in ch.lines], stiff=STIFF)      # (sin olvidar los ángulos de la sección: si no, acaba en zigzag)
            e2, te2 = off(ch, ML, corr)
            if e2 < best[0] - 0.02 and (te2 <= max(te, 0.8) + (0.3 if e2 < 0.7 * pc.err else 0.0) or not (low and top) and te2 <= 0.5 * pc.err):      # (una lámina entera tiene que cerrar por detrás; una concha se lleva a su sitio al pegarla)
                best, idle = (e2, ML, [ln["ang"] for ln in ch.lines]), 0
        pc.err, ML = best[:2]
        for ln, a in zip(ch.lines, best[2]):
            ln["ang"] = a
    for ln in ch.lines:
        k = ln["how"]
        ln["how"] = HOW["bend" if k == "roll" and not peel else k].format(a=f"{abs(ln['ang']):.0f}" if abs(ln["ang"]) >= 1 else f"{abs(ln['ang']):.1f}")
    # grosor de la espuma en cada franja (la cuña, a escalones)
    W = {}
    for k, (i, half) in enumerate(R):
        a, b = strips[i]
        if paper[i]:
            W[k] = (0.0, ff.PAPER)
            continue
        v = []
        for s in [s for s in S.values() if a[2] is not None or a[0](s) > b[0](s) + 1 or not wing[i]] or S.values():      # (sin las estaciones con mando, donde esa franja no existe)
            x = np.linspace(min(a[0](s), b[0](s)), max(a[0](s), b[0](s)), 7)
            v.append(np.interp(x, s["g"][s["g"] >= s["xn"]], s["tu" if wing[i] else "tl"][s["g"] >= s["xn"]]).mean())
        w1 = min(t, float(np.mean(v)))
        W[k] = (0.0, t if w1 > t - 0.35 or not wing[i] else round(max(w1 - 0.35, 0.8), 2))      # (un pelo menos: el escalón no debe morder la otra cara)
    F = pc.from_chain(ch, W)
    up = [wing[i] or paper[i] for i, _ in R]
    pc.up = {f["id"] for k, L in enumerate(F) for f in L if up[k]} if low and top else set()
    pc.kind = "skin" if low and top else "shell"
    pc.face = {f["id"]: "la cara de arriba" if wing[R[k][0]] else "la cara de abajo" for k, L in enumerate(F) for f in L}
    for f in pc.facets:
        if peel and f["w"][1] > 1:
            f["bare"] = True                                 # (por dentro ya no tiene papel)
    le = next((h["id"] for h in pc.hinges if h["kind"] == "bfold" and h["order"] == 1), "")
    for q in p.paths:
        if q["type"] == "remove":
            v = np.asarray(q["pts"], float)[:, 1] + lo[1]
            nose = q.get("what") == "foam" and v.min() < 0 < v.max()
            pc.strips.append({"outline": q["pts"], "what": q.get("what", "foam"), "hinge": le if nose else ""})
    if low:
        for W_, hl in ff._ctrl_paths(p, lambda H: H[:, 1].mean() + lo[1] > 0):
            pc.cut_ctrl((W_, hl), (ff._ctl_name(wc, fr, hl, lo), 1))
    if top:
        for W_, hl in ff._ctrl_paths(p, lambda H: H[:, 1].mean() + lo[1] < 0 and spoiler_cut(p, H) is None):
            g = pc.cut_ctrl((W_, hl), (ff._ctl_name(wc, fr, hl, lo), -1), True)
            if g:
                pc.face[g["id"]] = "la cara de arriba"
                if low:
                    pc.up.add(g["id"])
                g["bare"] = peel
    if low:
        tail(ff, pc, wc, S[y0], S[y1], lambda y, x: dev(y, x, -1), y0, y1)
    if top:
        for b in p.paths:                                    # spoiler: bisagra en bisel + corte en U
            if b["type"] == "bevel" and not b.get("arrow") and np.mean([v for _, v in b["pts"]]) + lo[1] < 0:
                H = np.asarray(b["pts"], float)
                q = spoiler_cut(p, H)
                if q is not None:
                    pc.island(np.vstack([q, H[1:-1][::-1]]), (H[0], H[-1]), "spoiler")
        n = max(2, round((t - fw.FEATHER) / 1.3))            # la cuña de dentro, a escalones, por líneas de igual grosor (no son pliegues)
        H = np.linspace(t - 0.6, fw.FEATHER, n + 1)
        aim = {f["id"] for f in pc.facets if (f["id"] in pc.up or not low) and f["w"][1] >= 1}
        for h, h2 in zip(H[:-1], H[1:]):
            aim = recut(ff, pc, aim, *[dev(y, thin_at(wc, y, h), 1) for y in (y1, y0)], round(max(0.5 * (h + h2) - 0.4, 0.8), 2), "Lija en cuña desde aquí hasta el borde.")
        # donde la cuerda hace codo a mitad del tramo, esas rectas no siguen la cuña: ninguna cara se queda más gruesa que la espuma que hay de verdad en ella
        V = np.vstack([np.c_[[[fr.a(s["y"], x), fb._v_up(s, x)] for x in X_], np.interp(X_, s["g"], s["tu"])] for s in D for X_ in [np.linspace(max(s["xw"] - 5, s["xn"]), s["x_te"] - 0.5, 14)]])
        for f in pc.facets:
            if (f["id"] in pc.up or not low) and f["w"][1] > 1 and f["w"][0] == 0:
                k = fb._pip_many(V[:, :2] - lo, f["C"][0])
                if k.sum() >= 3:
                    f["w"][1] = round(max(min(f["w"][1], float(np.median(V[k, 2])) + (0.4 if f["w"][1] > t - 0.1 else 0.0)), 0.8), 2)
    pc.places += [("R", ff.YM @ ML), ("L", ML)]              # la lámina se dibuja por dentro: sin reflejar es la del lado izquierdo
    if low and top:
        pc.te = [(np.array([fr.a(s["y"], s["x_te"]), fb._v_up(s, s["x_te"])]) - lo) for s in D]
        pc.te_fn = te_joint


def spoiler_cut(p, H):
    """El corte en U que empieza y acaba en los extremos de la bisagra H (un spoiler); None si es la de un mando, que se corta hasta el borde de atrás."""
    for q in p.paths:
        if q["type"] == "cut" and not q["closed"]:
            Q = np.asarray(q["pts"], float)
            if np.hypot(*(Q[0] - H[0])) < 0.5 and np.hypot(*(Q[-1] - H[-1])) < 0.5:
                return Q
    return None


def thin_at(wc, y, h):
    """Dónde (mm desde el borde de ataque) la espuma de la cara de arriba, lijada en cuña, mide h en la estación y."""
    r = fw._raw(wc, y)
    k = (r["g"] >= max(r["xw"] - 1, 0.3 * r["c"])) & (r["g"] <= r["xf"])
    return float(np.interp(-h, -r["tu"][k], r["g"][k])) if k.any() else r["xf"]


def tail(ff, pc, wc, s0, s1, dev, y0, y1):
    """El borde de fuga del intradós, lijado en cuña: su espuma baja a escalones en la última franja (no son pliegues: ángulo 0)."""
    end = {s["y"]: wc.x_be(s["y"]) for s in (s0, s1)}        # (el del ala entera: donde hay un mando en cuña la lámina acaba antes, pero la línea de la cuña es la misma)
    if min(end[s["y"]] - s["xf"] for s in (s0, s1)) < 5:
        return
    at = lambda s, k: s["xf"] + (end[s["y"]] - s["xf"]) * k
    w_at = lambda k: float(np.mean([np.interp(at(s, k), s["g"], s["tl"]) for s in (s0, s1)]))
    n = 3 if pc.t - w_at(1.0) > 2 else 2
    aim = {f["id"] for f in pc.facets if f["id"] not in pc.up and f["w"][1] >= 1}
    for j in range(1, n):
        w1 = w_at((j + 0.5) / n)
        if w1 < pc.t - 0.5:
            aim = recut(ff, pc, aim, dev(y0, at(s0, j / n)), dev(y1, at(s1, j / n)), round(max(w1, 0.8), 2), "Lija en cuña desde aquí hasta el borde.")


def recut(ff, pc, aim, a, b, w1, how, high=None):
    """Parte por la recta a→b las caras de `aim` sin doblarlas: lo que queda a la izquierda baja a w1 de grosor (medido desde el
    papel de abajo o, con `high`, desde la cara de arriba, que está a esa altura). Rehace el árbol de pliegues con los
    trozos que se tocan. → las caras de la izquierda."""
    u = (b - a) / np.hypot(*(b - a))
    n = np.array([-u[1], u[0]])
    old, new, kids, flat = list(pc.facets), [], {}, []
    for f in old:
        L, R = ff.split_line(f["C"], a, b) if f["id"] in aim else ([], [f["C"]])
        if L and R and max(abs(fb._area(c[0])) for c in L) < 2:      # (una uña al borde: se queda como está)
            L, R = [], [f["C"]]
        P = [(c, True) for c in L] + [(c, False) for c in R]
        if len(P) == 1:
            kids[f["id"]] = [(f, P[0][1])]
            continue
        J = [np.asarray(q[k], float)[:, :2].mean(0) for q in pc.selfj for i, k in ((2, 3), (4, 5)) if q[i] == f["id"]]      # el trozo que toca su bisagra conserva el nombre
        keep = min(range(len(P)), key=lambda i: (sum(float(ff._bdist(m[None], P[i][0][0])[0]) > 0.3 for m in J), P[i][1], -abs(fb._area(P[i][0][0]))))
        kids[f["id"]] = []
        for i, (C, left) in enumerate(P):
            if i == keep:
                g = f
            else:
                g = {**f, "bev": [], "id": f"f{pc._nf}", "w": list(f["w"])}
                pc._nf += 1
                new.append((g, f["id"]))
            kids[f["id"]].append((g, left))
            g["_C"] = [ff._arr(c) for c in C]
    back = [(f, f["C"]) for f in old]
    for L in kids.values():
        for g, _ in L:
            g["C"] = g.pop("_C", g["C"])
    E = []                                                   # (longitud, cara, cara, p, q, ángulo, datos del pliegue)
    for h in pc.hinges:
        p, q = np.array(h["p"]), np.array(h["q"])
        e = (q - p) / np.hypot(*(q - p))
        top = np.hypot(*(q - p))
        A, B = kids[h["a"]], kids[h["b"]]
        if len(A) == len(B) == 1:
            E.append((top, h["a"], h["b"], p, q, h))
            continue
        found = len(E)
        for x, _ in A:
            for y, _ in B:
                r = [(max(s0, t0, 0.0), min(s1, t1, top)) for cx in x["C"] for cy in y["C"] for s0, s1 in ff._on_line(cx, p, q, 0.05) for t0, t1 in ff._on_line(cy, p, q, 0.05)]      # (la tapa de un spoiler toca por un agujero)
                lo, hi = max(r, key=lambda v: v[1] - v[0], default=(0.0, 0.0))
                if hi - lo > 0.05:
                    E.append((hi - lo, x["id"], y["id"], p + e * lo, p + e * hi, h))
        if len(E) == found:                                  # un trozo unido por encima de una franja sin ancho no comparte recta: por cercanía
            g = np.linspace(0, top, 25)
            for x, _ in A:
                for y, _ in B:
                    k = np.flatnonzero(np.all([np.min([ff._bdist(p + e * g[:, None], c) for c in v["C"]], axis=0) < 0.35 for v in (x, y)], axis=0))
                    if len(k) > 1:
                        E.append((g[k[-1]] - g[k[0]], x["id"], y["id"], p + e * g[k[0]], p + e * g[k[-1]], h))
    for L in kids.values():
        for x, lx in L:
            for y, ly in L:
                if lx and not ly:
                    r = [(max(s0, t0), min(s1, t1)) for s0, s1 in ff._on_line(x["C"][0], a, b) for t0, t1 in ff._on_line(y["C"][0], a, b)]
                    lo, hi = max(r, key=lambda v: v[1] - v[0], default=(0.0, 0.0))
                    if hi - lo > 0.05:
                        E.append((hi - lo, y["id"], x["id"], a + u * lo, a + u * hi, {"angle": 0.0, "kind": "curve", "order": 3, "how": how, "gap": 0.0}))
    seen, H = {pc.root}, []
    E.sort(key=lambda e: (e[5]["kind"] == "hinge", -e[0]))   # (un mando partido en trozos cuelga de UNA bisagra: los trozos se unen entre sí)
    while True:
        e = next((e for e in E if (e[1] in seen) != (e[2] in seen)), None)
        if e is None:
            break
        _, x, y, p, q, h = e
        fwd = x in seen
        H.append((x if fwd else y, y if fwd else x, p, q, h["angle"] if fwd else -h["angle"], h["kind"], h["order"], h["how"], h["gap"], h.get("id")))
        seen |= {x, y}
    if len(seen) != len(old) + len(new):                     # algún trozo quedaría suelto: se deja como estaba
        for f, C in back:
            f["C"] = C
        return aim
    pc.facets += [g for g, _ in new]
    for g, i in new:
        for S in (pc.ctrl, getattr(pc, "up", ())):
            if i in S:
                S.add(g["id"])
        if i in getattr(pc, "face", ()):
            pc.face[g["id"]] = pc.face[i]
    top, used = max((int(h["id"][1:]) for h in pc.hinges), default=0), set()
    pc.hinges = []
    for *h, i in H:                                          # (las tiras apuntan a su pliegue por el nombre: se conserva)
        g = pc.hinge(*h)
        if i in used or i is None:
            top += 1
            i = f"h{top}"
        used.add(i)
        g["id"] = i
    out = {g["id"] for L in kids.values() for g, left in L if left and g["id"] in aim | {q["id"] for q, _ in new}}
    for g in pc.facets:
        if g["id"] in out:
            w = min(w1, g["w"][1] - g["w"][0])
            g["w"] = [0.0, w] if high is None else [round(high - w, 2), high]
    return out


# ------------------------------------------------------------------------------------------------------------ lo de dentro
def host(G, k, y0):
    """La pieza de la que sale el mando de un tramo: la concha de arriba o, si es una sola, la lámina."""
    L = {r[2]: G["done"][i] for i, r in G["skin"].items() if r[0] == k and r[2] in ("skin", "top") and r[3] == y0 and i in G["done"]}
    return L.get("top") or L.get("skin")


def on_ctrl(ff, pc, h, m):
    """La pieza viaja con el mando de `h` que tiene más cerca (m = un punto suyo en el avión, lado derecho)."""
    if h is None or not h.ctrl:
        return
    A = next(M_ for sd, M_ in h.places if sd == "R")
    T, best = ff.facet_mats(h.json_like()), None
    for f in h.facets:
        if f["id"] in h.ctrl:
            W = A @ T[f["id"]]
            q = (m - W[:3, 3]) @ W[:3, :3]
            d = 0.0 if fb._pip_many(q[None, :2], f["C"][0])[0] else float(ff._bdist(q[None, :2], f["C"][0])[0])
            if best is None or d - f["w"][1] < best[0]:
                best = (d - f["w"][1], f["id"])
    if best:
        pc.rides = {0: (h.id, best[1]), 1: (h.id, best[1])}
        pc.on_ctrl = best[1]


def upright(ff, pc, wc, y0, y1, role, ki, h_=None):
    """Tiras de canto: u a lo largo del ala, v hacia arriba, el grosor de delante a atrás."""
    p, t = pc.p, pc.t
    R = lambda y: fw._raw(wc, y)
    I = lambda y, x, *k: float(sum(np.interp(x, R(y)["g"], R(y)[q]) for q in k))
    ym = 0.5 * (y0 + y1)
    Y = None
    if role == "web":
        Y, xc = p.span, (lambda y: float(wc.spar_x(y, y0, y1)))
    elif role == "rear":
        c = wc.ctrls[ki - 1] if ki else next(c for c in wc.ctrls if c["sb"] > y0 + 1 and c["sa"] < y1 - 1)
        ca, cb = max(c["sa"], y0), min(c["sb"], y1)
        ya = ca + (0.8 if ca > y0 + 0.5 else t if y0 < 0.01 else 0.3)
        xc = lambda y: float(fw.x_fix(wc, y)) - t / 2
        g = np.linspace(ya, cb - 0.3, 200)
        Y = (ya, float(np.interp(p.hh[2], fw._along(wc, g, xc), g)))
    elif role == "front":
        c = wc.ctrls[ki - 1] if ki else next(c for c in wc.ctrls if c["sb"] > y0 + 1 and c["sa"] < y1 - 1)
        Y, xc = p.span, (lambda y: fw.ctl(wc, y, c)["xl"] + t / 2)
    else:
        Y, xc = (y0, y1), (lambda y: 0.5 * R(y)["xn"])
    zb = (lambda y: I(y, R(y)["xn"], "zl")) if role == "nose" else (lambda y: I(y, xc(y), "zl", "tl"))
    O = ff._arr(p.outline())
    W = O[:, 0].max()
    h = [float(O[np.abs(O[:, 0] - u) < 0.01][:, 1].max()) for u in (0.0, W)]
    n = max(1, round(p.qty / 2))
    pc.root = pc.facet(ff._contours(p))["id"]
    for j in range(n):
        P, Q = [], []
        for y, u, H in ((Y[0], 0.0, h[0]), (Y[1], W, h[1])):
            x0 = j * t if role == "nose" else xc(y) - t / 2
            for v in (0.0, H):
                for w in (0.0, t):
                    P.append([u, v, w])
                    Q.append(ff._worldn(wc, y, x0 + w, zb(y) + v, ym)[0])
        P, Q = np.array(P), np.array(Q)
        M = ff._kabsch(P, Q)
        pc.err = max(pc.err, float(np.linalg.norm(P @ M[:3, :3].T + M[:3, 3] - Q, axis=1).max()))
        if role == "nose":                                   # (lijada por delante: la del otro lado es la misma tira dada la vuelta)
            pc.places += [("R", M), ("L", ff.YM @ M)]
            pc.turn = True
        else:
            pc.place(M, True)
            if role == "front":
                on_ctrl(ff, pc, h_, Q.mean(0))
    if role == "nose":                                       # se lija redonda: aquí, un bisel arriba y otro abajo (el papel queda por fuera)
        for v0, v1 in ((0.0, 0.0), (h[0], h[1])):
            pc.facets[0]["bev"].append({"p": [0.0, v0], "q": [float(W), v1], "deg": 45.0 if n == 1 else 35.0, "w": t})


def low(ff, pc, wc, y0, y1, ki, h):
    """Cara de abajo de un mando en cuña: plana, con el papel de fuera hacia abajo y la cuña de atrás lijada por dentro. Viaja con el mando."""
    p, t = pc.p, pc.t
    c = wc.ctrls[ki - 1] if ki else next(c for c in wc.ctrls if c["sb"] > y0 + 1 and c["sa"] < y1 - 1)
    D, ym = fw.low_pts(wc, y0), 0.5 * (y0 + y1)
    Y = np.linspace(*p.span, 9)
    C = [fw.ctl(wc, y, c) for y in Y]
    P, Q = [], []
    for y, q in zip(Y, C):
        r = fw._raw(wc, y)
        for x in np.linspace(q["xl"], q["xb"], 4):
            P.append([*(np.array(D(y, x)) - p.lo0), 0.0])
            Q.append(ff._worldn(wc, y, x, float(np.interp(x, r["g"], r["zl"])), ym)[0])
    P, Q = np.array(P), np.array(Q)
    M = ff._kabsch(P, Q)
    pc.err = float(np.linalg.norm(P @ M[:3, :3].T + M[:3, 3] - Q, axis=1).max())
    pc.root = pc.facet(ff._contours(p))["id"]
    # la cuña, a escalones, como en el borde de atrás del ala
    E = [(y, max(fw._raw(wc, y)["xf"], q["xl"]), q["xb"]) for y, q in ((Y[-1], C[-1]), (Y[0], C[0]))]
    if min(b - a for _, a, b in E) >= 5:
        at = lambda e, k: e[1] + (e[2] - e[1]) * k
        w_at = lambda k: float(np.mean([np.interp(at(e, k), fw._raw(wc, e[0])["g"], fw._raw(wc, e[0])["tl"]) for e in E]))
        n, aim = 3 if t - w_at(1.0) > 2 else 2, {pc.root}
        for j in range(1, n):
            w1 = w_at((j + 0.5) / n)
            if w1 < t - 0.5:
                aim = recut(ff, pc, aim, *[np.array(D(e[0], at(e, j / n))) - p.lo0 for e in E], round(max(w1, 0.8), 2), "Lija en cuña desde aquí hasta el borde.")
    pc.place(M, True)
    # por dónde se pega por detrás: la línea donde la cara de arriba llega a su canto afilado
    L = []
    for y in np.linspace(p.span[0] + 1, p.span[1] - 1, 41):
        q, r = fw.ctl(wc, y, c), fw._raw(wc, y)
        x = min(max(r["xf"], q["xl"] + 1.0), q["xt"]) - 1.0
        L.append([*(np.array(D(y, x)) - p.lo0), float(np.interp(x, r["g"], r["tl"]))])
    pc.lap = np.array(L)
    on_ctrl(ff, pc, h, Q.mean(0))


# ------------------------------------------------------------------------------------------------------------ uniones que no salen del contacto
def te_joint(ff, pc, c, close, t):
    """El canto afilado del extradós sobre el intradós, donde se tocan (delante de una bisagra lo cierra su larguerillo)."""
    W = {f["id"]: c["M"] @ c["T"][f["id"]] for f in pc.facets}
    up = [f for f in pc.facets if f["id"] in pc.up and f["w"][1] > ff.PAPER + 0.1 and f["id"] not in pc.ctrl]
    dn = [f for f in pc.facets if f["id"] not in pc.up and f["id"] not in pc.ctrl]
    seg, cur = [], None
    T = np.array(pc.te)
    g = np.linspace(0, len(T) - 1, 4 * len(T))
    U = np.c_[np.interp(g, np.arange(len(T)), T[:, 0]), np.interp(g, np.arange(len(T)), T[:, 1]) + 0.6]
    hit = [None] * len(U)
    left = np.ones(len(U), bool)
    for f in up:                                             # cada punto, en la primera cara que lo tiene
        i = np.flatnonzero(left)
        i = i[fb._pip_many(U[i], f["C"][0])] if len(i) else i
        if not len(i):
            continue
        left[i] = False
        A = np.c_[U[i], np.full(len(i), f["w"][1])]
        X = A @ W[f["id"]][:3, :3].T + W[f["id"]][:3, 3]
        for q in dn:
            B = (X - W[q["id"]][:3, 3]) @ W[q["id"]][:3, :3]
            k = np.abs(B[:, 2] - q["w"][1]) <= ff.TOUCH - 0.05
            if k.any():
                k[k] = fb._pip_many(B[k, :2], q["C"][0])
            for n in np.flatnonzero(k):
                hit[i[n]] = hit[i[n]] or (f["id"], q["id"], A[n], np.array([B[n, 0], B[n, 1], q["w"][1]]))
    for h in hit:
        if h and cur and cur[0][:2] == h[:2]:
            cur.append(h)
        else:
            cur = [h] if h else None
            if h:
                seg.append(cur)
    C = []
    for q in seg:
        ln = float(np.linalg.norm(q[-1][2] - q[0][2]))
        if ln >= 5:
            k = sorted({0, len(q) // 2, len(q) - 1})
            C.append({"a": (q[0][0], np.array([q[i][2] for i in k])), "b": (q[0][1], np.array([q[i][3] for i in k])), "how": "edge", "area": 0.0, "len": ln})
    if not C:
        return []
    return [{"kind": "caliente", "step": close.get(getattr(pc.p, "wing", None) or "wing", c["step"]), "a": c, "b": c, "what": "el borde de atrás de la cara de arriba con la de abajo", "key": ("caliente", pc.id, "te"),
             "C": sorted(C, key=lambda q: -q["len"])}]


def _tight(ff, q, c, h):
    """La zona de pegado, encogida hacia su centro hasta que las dos caras se tocan de verdad (es una cuña y aquí se dibuja a escalones)."""
    A, B = c["M"] @ c["T"][q["a"][0]], h["M"] @ h["T"][q["b"][0]]
    P = np.array(q["a"][1], float)
    for k in (1.0, 0.75, 0.5, 0.3, 0.15):
        Pk = P.mean(0) + (P - P.mean(0)) * k
        X = Pk @ A[:3, :3].T + A[:3, 3]
        Y = (X - B[:3, 3]) @ B[:3, :3]
        Y[:, 2] = q["b"][1][0][2]
        if np.linalg.norm(Y @ B[:3, :3].T + B[:3, 3] - X, axis=1).max() <= ff.TOUCH:
            return {**q, "a": (q["a"][0], Pk), "b": (q["b"][0], Y)}
    return None


def low_joints(ff, cop):
    """La cara de abajo y el frente de un mando, con él y entre sí (los mandos no entran en la búsqueda de contactos: se mueven)."""
    at = {c["id"]: i for i, c in enumerate(cop)}
    out = []

    def crew(pc, f):
        """Las caras del mando al que pertenece f (la cuña lo parte en trozos)."""
        S, more = {f}, True
        while more:
            more = False
            for h in pc.hinges:
                if h["kind"] != "hinge" and h["a"] in pc.ctrl and h["b"] in pc.ctrl and (h["a"] in S) != (h["b"] in S):
                    S |= {h["a"], h["b"]}
                    more = True
        return S
    on = [(i, c, at.get(c["ride"][0] + "_" + c["side"])) for i, c in enumerate(cop) if getattr(c["pc"], "on_ctrl", None) is not None and c["ride"]]
    bodies = lambda i, ids=None: [ff.Body(i, q, cop[i]["M"] @ cop[i]["T"][q["id"]]) for q in cop[i]["pc"].facets if ids is None or q["id"] in ids]

    def join(i, j, A, B):
        for tol in (ff.TOUCH, 2.5, 4.0):
            C = ff.contacts(A, B, tol)
            C = [q for q in C if q["how"] == "area"] or C
            if C:
                break
        C = [q for q in [_tight(ff, q, cop[i], cop[j]) for q in sorted(C, key=lambda q: -q["len"])[:3]] if q]
        if C:
            out.append((i, j, "caliente", C) if i < j else (j, i, "caliente", [{**q, "a": q["b"], "b": q["a"], "n": -q["n"]} for q in C]))
    def lap(i, j, A, B):
        """El pegado de atrás: las dos cuñas se tocan a lo largo de una línea (aquí van dibujadas a escalones: se marca a media altura entre las dos)."""
        L, hit = cop[i]["pc"].lap, []
        W = cop[i]["M"] @ next(iter(cop[i]["T"].values()))   # (la pieza es plana: todas sus caras tienen la misma postura)
        X = L @ W[:3, :3].T + W[:3, 3]
        Za, Zb = ([next((q for q in S if fb._pip_many(((x - q.W[:3, 3]) @ q.W[:3, :3])[None, :2], q.C[0])[0]), None) for x in X] for S in (A, B))
        for x, a, b in zip(X, Za, Zb):
            if a and b:
                u, v = (x - a.W[:3, 3]) @ a.W[:3, :3], (x - b.W[:3, 3]) @ b.W[:3, :3]
                m = 0.5 * ((np.r_[u[:2], a.w1] @ a.W[:3, :3].T + a.W[:3, 3]) + (np.r_[v[:2], b.w1] @ b.W[:3, :3].T + b.W[:3, 3]))
                hit.append((a, b, (m - a.W[:3, 3]) @ a.W[:3, :3], (m - b.W[:3, 3]) @ b.W[:3, :3]))
            else:
                hit.append(None)
        C, run = [], []
        for h in hit + [None]:
            if h and (not run or run[-1][:2] == h[:2]):
                run.append(h)
                continue
            if len(run) > 1:
                k = [run[0], run[len(run) // 2], run[-1]]
                C.append({"a": (run[0][0].fid, np.array([q[2] for q in k])), "b": (run[0][1].fid, np.array([q[3] for q in k])), "how": "edge", "area": 0.0, "len": float(np.linalg.norm(run[-1][2] - run[0][2])), "n": np.array(W[:3, 2])})
            run = [h] if h else []
        C = sorted(C, key=lambda q: -q["len"])
        C = [q for q in C if q["len"] > 5] or [q for q in C if q["len"] > 1]          # (el trocito de un mando que apenas entra en un tramo)
        if C:
            out.append((i, j, "caliente", C) if i < j else (j, i, "caliente", [{**q, "a": q["b"], "b": q["a"], "n": -q["n"]} for q in C]))
        else:
            join(i, j, A, B)
    for n, (i, c, j) in enumerate(on):
        if j is None:
            continue
        ids = crew(cop[j]["pc"], c["pc"].on_ctrl)
        (lap if hasattr(c["pc"], "lap") else join)(i, j, bodies(i), bodies(j, ids))
        for i2, c2, j2 in on[:n]:                            # el frente con la cara de abajo del mismo mando
            if j2 == j and c2["pc"].on_ctrl in ids and c2["pc"] is not c["pc"]:
                join(i, i2, bodies(i), bodies(i2))
    return out


# ------------------------------------------------------------------------------------------------------------ varillas del ala
def _seg(ff, wc, u, v, y0, y1, dx, z, r):
    """Varilla recta de la estación u a la v del tramo [y0, y1]: (P0, P1, radio) en el lado derecho."""
    e = [min(max(y, y0 + 0.6), y1 - 0.6) for y in (u, v)]
    return [ff._world(wc, y, float(wc.spar_x(y, y0, y1)) + dx, float(z(y)))[0] for y in e] + [r]


def rods(ff, G):
    """Las varillas que los planos mandan comprar para las alas: {ala: {text, L: [{P, r, up, slot}]}}."""
    out, foam, t = {}, G["foam"], G["foam"]["thickness"]
    for k, wc in G["W"].items():
        tr = [(u, v, ps) for u, v, ps in wc.tr] if G["v3"] else [(u, v, {q: 1 for q in ("spar",) if any(p.id == f"spar_{i + 1}" for p in G["parts"])}) for i, (u, v) in enumerate(G["tramos"])]
        L, text, late = [], "", ""
        top = any(r[0] == k and r[2] in ("top", "step") for r in G["skin"].values())      # la cara (o la capa) de arriba es otra pieza, que llega al cerrar: su varilla va con ella
        fold = (wc.method if G["v3"] else foam["wing_method"]) == "ft_fold"
        if wc.tech:
            for u, v, _ in tr:
                e = min(v, wc.rod_end)
                if e - u > 20 and wc.__dict__.get("rods"):
                    for _, dx, sg in wc.rods:
                        z = (lambda y, dx=dx, sg=sg, u=u, v=v: float(fw.face(wc, y, float(wc.spar_x(y, u, v)) + dx, sg)) - sg * (fw.ROD / 2 + 0.4)) if fold else (lambda y, sg=sg: (2 * t if sg > 0 else 0.0) - sg * (fw.ROD / 2 + 0.4))
                        P = _seg(ff, wc, u, e, u, v, dx, z, fw.ROD / 2)
                        L.append({"P": P[:2], "r": P[2], "up": sg > 0, "slot": True, "late": top and sg > 0})
            if L:
                kind = wc.rods[0][0]
                nu = sum(1 for q in wc.rods if q[2] > 0)
                name = lambda n: {"bamboo": "1 brocheta" if n == 1 else f"{n} brochetas"}.get(kind, "1 varilla de carbono" if n == 1 else f"{n} varillas de carbono") + f" Ø3 × {wc.rod_end:.0f} mm"
                sunk = lambda n: "hundida en su ranura (líneas moradas)" if n == 1 else "hundidas en sus ranuras (líneas moradas)"
                more = (" Si no llega, solapa dos trozos 5 cm." if kind == "bamboo" and wc.rod_end > 280 else "") + (
                    " En la unión de los tramos, córtala: cada trozo va en el suyo y la llave los une." if sum(min(v, wc.rod_end) - u > 20 for u, v, _ in tr) > 1 else "")
                up, dn = "la capa de arriba" if not fold else "la cara de arriba", "la capa de abajo" if not fold else "la cara de abajo"
                nd = len(wc.rods) - nu
                if not top and nu and nd:
                    text = f"Pega {name(nu + nd)} en cada mitad, {nu} en {up} y {nd} en {dn}, {sunk(2)}." + more
                elif not top or nd:
                    n = nd or nu
                    text = f"Pega {name(n)} en cada mitad, en {dn if nd else up}, {sunk(n)}." + more
                if top and nu:
                    late = f"Antes de colocar {up}, pégale por dentro {name(nu)} en cada mitad, {sunk(nu)}." + more
        elif foam["spar"] != "foam_box":
            r = (wc.spar_d if foam["spar"] == "carbon" else 3.0) / 2
            for u, v, _ in tr:
                e = min(v, getattr(wc, "spar_end", v) if G["v3"] else v)
                if e - u > 20:
                    P = _seg(ff, wc, u, e, u, v, 0.0, lambda y, u=u, v=v: float(ff._low(wc, y, float(wc.spar_x(y, u, v)))) + (t if fold else 0.3) + r, r)
                    L.append({"P": P[:2], "r": r, "up": False, "slot": not fold})
            what = f"el tubo de carbono Ø{2 * r:g}" if foam["spar"] == "carbon" else "las brochetas Ø3 (dos, solapadas 5 cm)"
            text = f"Pega {what} sobre la línea gris de la cara de abajo, a todo lo largo." if fold else f"Mete {what} en la ranura de la placa, con cola, y tápala con cinta."
        elif fold and G["v3"]:                               # el ala de antes, donde es demasiado fina para el larguero de espuma
            for i, (u, v, ps) in enumerate(tr):
                ye = min(v - (t if v >= wc.L - 0.1 else 0), wc.spar_end)
                ya = u + (t if i == 0 else 0)
                sp = ps.get("spar")
                if sp is None:
                    a, e = ya, ye
                elif getattr(sp, "flat", False):
                    a, e = sp.span[1] - 60, ye if ye - sp.span[1] > 80 else -1
                else:
                    a, e = sp.span[1] - 60, min(v, wc.L) if sp.span[1] < min(v, wc.spar_end) - 80 else -1
                if e < 0:
                    continue
                dx = 0.0 if sp is None else min(max(0.16 * wc.chord(a), 14.0), 45.0) / 2 + 3.0
                P = _seg(ff, wc, a, e, u, v, dx, lambda y, u=u, v=v, dx=dx: float(ff._low(wc, y, float(wc.spar_x(y, u, v)) + dx)) + t + 1.5, 1.5)
                L.append({"P": P[:2], "r": 1.5, "up": False, "slot": False, "len": e - a, "tail": sp is not None})
            if L:
                one = lambda q: f"una brocheta Ø3 de {q['len']:.0f} mm" + (" a continuación del larguero, solapada 6 cm" if q["tail"] else "")
                text = "Aquí el ala es demasiado fina para un larguero de espuma: pega en cada mitad " + " y ".join(one(q) for q in L) + ", sobre la línea gris de la cara de abajo. Hazlo antes de cerrar: después ya no entra."
        if L:
            out[k] = {"text": text, "late": late, "L": L}
    return out


def _between(box, x, z):
    """¿Cruza el tubo de la turbina la recta que va de lado a lado del fuselaje por (x, z)? → radio del tubo o 0."""
    e = getattr(box, "edf", None)
    return max(e["r_t"], e["r_e"]) if e and x > e["x"] - 4 and abs(z - e["z"]) < max(e["r_t"], e["r_e"]) + 3 else 0.0


def tail_rod(ff, G):
    """La varilla Ø3 que une las dos mitades del estabilizador → {P, both, text} o None (los planos la mandan comprar y no la dibujan)."""
    q = next((q for q in G["ctx"].get("rods", []) if q[3] == "unión del estabilizador"), None)
    h = next((p for p in G["parts"] if p.id == "htail_half"), None)
    if q is None or h is None or G["box"] is None:
        return None
    t, ln, X0, box = G["foam"]["thickness"], q[1], h.info["X0"], G["box"]
    S = [np.asarray(v, float) for v, w in box.side_holes if w == "cola"]
    if G["ctx"]["tail"].get("mode") == "halves" and S:       # pasa por la ranura de delante, hundida en la lengüeta
        v = min(S, key=lambda v: v[:, 0].min())
        x, z = 0.5 * (v[:, 0].min() + v[:, 0].max()), 0.5 * (v[:, 1].min() + v[:, 1].max()) - t / 2 + 1.5
        r = _between(box, x, z)
        if r:
            a, b = r + 1.0, float(box.half(x)) + 60.0
            return {"P": [(x, a, z), (x, b, z)], "both": True, "text": f"Refuérzalo con la varilla Ø3 de la lista. Por en medio pasa el tubo de la turbina, así que no puede cruzar: corta dos trozos de {b - a:.0f} mm y pega uno por debajo de cada mitad, "
                    f"hundido en la lengüeta de delante, con 6 cm dentro del estabilizador y la punta asomando por dentro del costado."}
        return {"P": [(x, -ln / 2, z), (x, ln / 2, z)], "both": False, "text": f"Refuérzalo con la varilla Ø3 de {ln:.0f} mm: haz una ranura por debajo de cada mitad, en la lengüeta de delante (no está marcada en el plano), "
                "cruza la varilla por las dos ranuras del fuselaje y pega encima las dos mitades."}
    H = [ff._arr(c) + h.lo0 for c in ff._holes(h)]           # a tope: por debajo, lejos de las ranuras de la deriva y de la bisagra
    c = float(np.ptp(ff._arr(h.outline())[:, 1]))
    x = next((X0 + c * f for f in (0.3, 0.36, 0.24, 0.42, 0.18, 0.48) if not any(k[:, 1].min() - 4 < -c * f < k[:, 1].max() + 4 and k[:, 0].min() < 8 for k in H)), X0 + 0.3 * c)
    z = h.info["zc"] - t / 2 + 1.5
    return {"P": [(x, -ln / 2, z), (x, ln / 2, z)], "both": False, "text": f"Únelas a tope con la varilla Ø3 de {ln:.0f} mm, hundida por debajo en una ranura (no está marcada en el plano), y pon cinta por arriba y por abajo."}


def more_rods(ff, G):
    """Las otras varillas de la lista que los planos no dibujan: [(id, nombre, P0, P1, ¿a los dos lados?, comienzo del título del paso)]."""
    out = []
    ln = lambda w: next((q[1] for q in G["ctx"].get("rods", []) if q[3] == w), None)
    t = G["foam"]["thickness"]
    for p in G["parts"]:
        if p.id == "tipfloat_strut" and ln("flotadores de punta"):
            s = p.sols[0]
            O, y = ff._arr(s.C[0]), float(s.m.pos(0.0, 0.0, 0.0)[1])
            x = 0.5 * (O[:, 0].min() + O[:, 0].max())
            z = [v for a, b in ff._on_line_z(O, x) for v in (a, b)]
            out.append(("tipfloat_rod", "Varilla Ø3 (montante del flotador de punta)", (x, y, min(z) - 9), (x, y, max(z) + 9), True, "Montantes de los flotadores de punta"))
        if p.id == "tail_bridge" and ln("travesaño de la cola") and G["B"]:
            O = ff._arr(p.sols[0].C[0])
            w = 2 * float(np.abs(O[:, 1]).max()) - 2 * G["B"]["y"]                # ancho de un larguero: entre los dos cabe la varilla recortada
            x, z = 0.5 * (O[:, 0].min() + O[:, 0].max()), float(p.sols[0].m.pos(0.0, 0.0, 0.0)[2]) - 1.5
            y = G["B"]["y"] - w / 2 - 0.5
            G["bridge_rod"] = 2 * y
            out.append(("tail_bridge_rod", "Varilla Ø3 (refuerzo del travesaño de la cola)", (x, -y, z), (x, y, z), False, "Apoyo de la cola"))
    b, h = (G["ctx"].get("tail") or {}).get("bar"), next((p for p in G["parts"] if p.id in ("htail", "htail_half")), None)
    if b and h is not None:                                  # dos cuerpos: la del estabilizador, en su ranura
        z = h.info["zc"] + t / 2 - b["d"] / 2
        out.append(("tail_bar_rod", f"Varilla Ø{b['d']:g} (del estabilizador, de un cuerpo al otro)", (b["x"], -b["e"], z), (b["x"], b["e"], z), False, "Estabilizador"))
    return out


def tail_rod_joints(ff, G, cop):
    """La varilla del estabilizador, en su ranura de cada mitad."""
    q, out = G.get("tail_rod"), []
    if not q:
        return out
    a, b = (np.asarray(v, float) for v in q["P"])
    P = a + (b - a) * np.linspace(0, 1, 121)[:, None]
    P = np.vstack([P, P * (1, -1, 1)])
    P = P[np.argsort(P[:, 1])]
    for c in (c for c in cop if c["p"].id == "htail_half"):
        for f in c["pc"].facets:
            M = c["M"] @ c["T"][f["id"]]
            L = (P - M[:3, 3]) @ M[:3, :3]
            k = fb._pip_many(L[:, :2], f["C"][0]) & (L[:, 2] > f["w"][0] - 0.5) & (L[:, 2] < f["w"][1] + 0.5)
            if f["id"] in c["pc"].ctrl or k.sum() < 2:
                continue
            w = min(f["w"], key=lambda w: abs(w - L[k][0, 2]))
            A = np.array([[*L[k][i, :2], w] for i in (0, -1)])
            out.append({"kind": "caliente", "step": c["step"], "a": c, "b": c, "what": "la varilla del estabilizador en su ranura, por debajo", "key": ("rod", "tail"),
                        "C": [{"a": (f["id"], A), "b": (f["id"], A.copy()), "how": "edge", "area": 0.0, "len": float(np.linalg.norm(A[1] - A[0]))}]})
    return out


def rod_joints(ff, G, cop, step, close):
    """La varilla se pega a su cara (ranura o línea gris) y, si va suelta entre las dos pieles, también a la otra al cerrar."""
    Q = []
    for k, W in G["rods"].items():
        for n, q in enumerate(W["L"]):
            for c in cop:
                role = G["skin"].get(id(c["p"]), (None, None, ""))
                if role[0] != k or role[2] not in ("skin", "top", "step") or not c["side"]:
                    continue
                Y = np.array([1.0, -1.0, 1.0]) if c["side"] == "L" else np.ones(3)
                P = (np.asarray(q["P"][0]) + (np.asarray(q["P"][1]) - q["P"][0]) * np.linspace(0.02, 0.98, 25)[:, None]) * Y
                for up in (False, True):
                    if q["slot"] and up != q["up"]:
                        continue
                    if c["pc"].kind == "skin":
                        F = [f for f in c["pc"].facets if (f["id"] in c["pc"].up) == up]
                    else:
                        if up != (role[2] in ("top", "step")):
                            continue
                        F = c["pc"].facets
                    hit = {}
                    for f in F:
                        if f["w"][1] < 1 or f["id"] in c["pc"].ctrl:
                            continue
                        M = c["M"] @ c["T"][f["id"]]
                        L = (P - M[:3, 3]) @ M[:3, :3]
                        ok = ff.fb._pip_many(L[:, :2], f["C"][0]) & (L[:, 2] > f["w"][0] - 1.0) & (L[:, 2] < f["w"][1] + q["r"] + 2.0)
                        if ok.sum() >= 2:
                            hit[f["id"]] = (int(ok.sum()), f, L[ok])
                    if not hit:
                        continue
                    C = []
                    for m, f, L in sorted(hit.values(), key=lambda h: -h[0]):
                        A = np.array([[*L[0, :2], f["w"][1]], [*L[-1, :2], f["w"][1]]])
                        ln = float(np.linalg.norm(A[1] - A[0]))
                        if ln > 8:
                            C.append({"a": (f["id"], A), "b": (f["id"], A.copy()), "how": "edge", "area": 0.0, "len": ln})
                    if not C:
                        continue
                    st = max(c["step"], step.get(k, 0), close.get(k, 0) if up and not q["slot"] else 0)
                    face = "la cara de arriba" if up else "la cara de abajo"
                    Q.append({"kind": "caliente", "step": st, "a": c, "b": c, "what": f"la varilla del larguero {'en su ranura de' if q['slot'] else 'con'} {face}", "key": ("rod", c["pc"].id, n, up), "C": C})
    return Q


# ------------------------------------------------------------------------------------------------------------ pasos de un ala nueva
def stages(add, wc, k, lab, m, has, rods, crad, sk, ofw, servo, paper, pads=False, ribs=True, bead=False):
    is_ = lambda *r: (lambda c, k=k: sk(c)[0] == k and sk(c)[2] in r)
    peel = wc.foam["wing_opts"]["peel"]
    early, late = (rods or {}).get("text", ""), (rods or {}).get("late", "")
    if m != "ft_fold":
        solid = wc.tech == "solid"
        add(f"{lab}: placa", "Corta las capas y deja la de abajo sobre la mesa" + (" (o sobre sus cunas: así queda curva como el perfil)." if solid else ".") + (" Quita el papel de las caras que se van a tocar (zona rayada)." if peel else ""), lambda c: is_("skin")(c) or crad(c))
        if early:
            add(f"{lab}: varillas", early, None, rod=k)
        add(f"{lab}: capa de arriba" if solid else f"{lab}: capa del escalón", (late + " " if late else "") + "Pega la otra capa encima, alineada con el borde de ataque, con peso hasta que agarre." + ("" if solid else " El escalón de arriba es a propósito: así es este perfil." + (" El mando es la misma placa de abajo." if wc.ctrls else "")) + (" Luego lija las dos juntas con un taco largo hasta la forma del perfil: redondo delante y afinado detrás." if solid else ""), is_("step"))
        add(f"{lab}: refuerzo", "Pega el refuerzo encima, alineado con el borde de ataque. Luego lija el borde de ataque redondo.", is_("dbl"))
        add(f"{lab}: tacos de los montantes", "Pega un taco en cada agujero de varilla. Si uno no cabe porque ahí ya hay otra pieza, no hace falta.", lambda c, k=k: c.get("tag") == k)
        return
    two = "top" in has
    add(f"{lab}: prepara las láminas", ("Quita el papel de dentro (la zona rayada); si se resiste, humedécelo un poco. " if peel else "") + ("" if two else "Quita la espuma de la tira rayada del borde de ataque, sin romper el papel de fuera. ")
        + ("En cada mando, abre la bisagra en la cara de arriba: corte en V a 45° por dentro, sin tocar el papel de fuera. Corta también sus dos extremos. " if "low" in has else "")
        + "Rueda la plancha sobre el canto de la mesa para que tome la curva y lija en cuña el borde de atrás. "
        + ("Empieza por la cara de abajo (intradós), con las marcas hacia arriba." if two else "Déjala abierta, con las marcas hacia arriba: la mitad donde van el alma y las costillas es la cara de abajo (intradós) y la otra, la de arriba (extradós).")
        + (" Apóyala en sus cunas, que le dan la forma." if any_cradle(wc) else ""), lambda c: is_("skin")(c) or crad(c))
    if early:
        add(f"{lab}: varillas", early, None, rod=k)
    add(f"{lab}: tacos de los montantes", "Pega un taco por dentro en cada agujero de varilla" + (", antes que el alma" if "web" in has else "") + ". Si uno roza o llega a la bisagra de un mando, córrelo hacia delante o recórtalo: el mando tiene que quedar libre. Si no cabe, no hace falta: ya hay espuma maciza.", lambda c, k=k: c.get("tag") == k and not c.get("top"))
    add(f"{lab}: larguero", " ".join((["Pega el alma del larguero de canto, bien derecha, sobre la línea gris."] if "web" in has else []) + (["Pega el larguerillo delante de la bisagra del mando: cierra el ala por detrás."] if "rear" in has else [])), is_("web", "rear"))
    add(f"{lab}: costillas", "Pega las costillas de pie sobre la cara de abajo, cada trozo a su lado del alma: dan la forma del perfil.", lambda c, k=k: ofw(c, k) and c["p"].group == "rib")
    add(f"{lab}: borde de ataque", "Pega la tira contra el canto de la cara de abajo. Cuando enfríe, líjala redonda siguiendo la punta de las costillas.", is_("nose"))
    inn = [q for q, r in (("el alma", "web"), ("el larguerillo", "rear")) if r in has] + (["las costillas"] if ribs else []) + ["la cuña de atrás"]
    add(f"{lab}: cierra la cara de arriba", servo + (late + " " if late else "") + ("Pega también por dentro de la cara de arriba sus tacos de los montantes; si uno topa con el de abajo, no hace falta: ya hay espuma maciza. " if pads else "") + "Pon cola en " + ", en ".join(inn[:-1]) + (" y en " if len(inn) > 1 else "") + inn[-1] + (", y un cordón grueso de cola sobre la línea gris donde no cabe el alma: pega una cara con la otra" if bead else "") + (". Pasa la cara de arriba por encima" if not two else ". Trae la cara de arriba, ya curvada, bájala") + " y aprieta hasta que enfríe."
        + (" El papel suelto envuelve el borde de ataque." if not two else " Forra el borde de ataque con cinta.")
        + (" El mando queda suelto por detrás: todavía le falta su cara de abajo." if "low" in has else " " + SMOOTH), (lambda c, k=k: is_("top")(c) or c.get("tag") == k and c.get("top")) if two else None, close=k)
    add(f"{lab}: cara de abajo de los mandos", "Lija en cuña, por dentro, la cara de abajo de cada mando, desde la línea «cuña» hasta el borde de atrás. " + ("Pega primero el frente del mando, de pie, al borde de la ranura. " if "front" in has else "") + "Con el ala boca abajo, pega la cara de abajo de cada mando en su hueco. Alinéala con el borde de atrás del ala. "
        "Junto a la bisagra queda una ranura libre: sin cola ahí, es la que deja bajar el mando. " + SMOOTH, is_("low", "front"))


def any_cradle(wc):
    return bool(getattr(wc, "_has_cradle", False))
