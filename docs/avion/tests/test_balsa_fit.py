"""BALSA: que las piezas encajen (docs/avion/specs/balsa_spec.md §9.1). `docs/avion/tests/heavy.sh .venv/bin/python docs/avion/tests/test_balsa_fit.py [tipo] [mm|in] [avion]`

Dos partes. `common(m, b)` sirve para cualquier trozo del avión (ala, cuerpo, cola): uniones completas, anchos, encaje en 3D y nada solapado; devuelve una lista
de fallos. `wing(m, …)` mira lo propio del ala. Se mide en los polígonos y en 3D, con cuentas aparte de las de balsa_wing.
Sin argumentos: el ala sola en los 21 casos, en mm y en pulgadas, y variantes raras. Con `avion`, además, el avión entero (balsa.full)."""
import json, math, os, sys, time

sys.dont_write_bytecode = True
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.path.insert(0, ROOT)
import numpy as np  # noqa: E402
from mech3d import aircraft as ac, balsa, balsa_geo as geo, balsa_wing as bw, foam_v3 as v3, foamboard as fb  # noqa: E402

HOL = {"balsa": 0.0, "ply": 0.05, "birch": 0.05}
YES7 = ["trainer", "trainer_low", "sport", "stol", "glider", "motoglider", "bush"]
CUT = ("slot", "tab", "notch", "hole")


# ------------------------------------------------------------------------------------------------ medir en polígonos
def cast(p, o, d, loops=None):
    """Distancias (ordenadas) desde el punto o, en la dirección d, hasta cada línea de corte de la pieza."""
    o, d = np.asarray(o, float), np.asarray(d, float) / np.hypot(*d)
    out = []
    for C in loops or [p.out, *p.holes]:
        A, B = np.asarray(C), np.roll(C, -1, 0)
        e, q = B - A, A - o
        den = d[0] * e[:, 1] - d[1] * e[:, 0]
        with np.errstate(divide="ignore", invalid="ignore"):
            t, u = (q[:, 0] * e[:, 1] - q[:, 1] * e[:, 0]) / den, (q[:, 0] * d[1] - q[:, 1] * d[0]) / den
        k = (np.abs(den) > 1e-12) & (u >= -1e-9) & (u <= 1 + 1e-9) & (t > 1e-9)
        out += t[k].tolist()
    return sorted(out)


def vspan(p, u, loop=None):
    """Tramos macizos [(v0, v1)…] de la vertical u de la pieza (sin agujeros)."""
    P = p.out if loop is None else loop
    A, B = np.asarray(P), np.roll(P, -1, 0)
    k = (A[:, 0] > u) != (B[:, 0] > u)
    v = np.sort(A[k, 1] + (u - A[k, 0]) * (B[k, 1] - A[k, 1]) / (B[k, 0] - A[k, 0]))
    return list(zip(v[0::2], v[1::2]))


def solid(p, q):
    """¿Qué puntos caen en la madera?"""
    r = geo.inside(q, p.out)
    for h in p.holes:
        r &= ~geo.inside(q, h)
    return r


def crosses(P):
    P = np.asarray(P, float)
    A, r, n, hits = P, np.roll(P, -1, 0) - P, len(P), 0
    X = lambda a, b: a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]
    for i in range(n - 2):
        j = np.arange(i + 2, n - (i == 0))
        d = X(r[i], r[j])
        with np.errstate(divide="ignore", invalid="ignore"):
            t, u = X(A[j] - A[i], r[j]) / d, X(A[j] - A[i], np.broadcast_to(r[i], r[j].shape)) / d
        hits += int(((t > 1e-9) & (t < 1 - 1e-9) & (u > 1e-9) & (u < 1 - 1e-9)).sum())
    return hits


# ------------------------------------------------------------------------------------------------ comprobadores comunes
def joints(m):
    """1. Cada unión con sus dos zonas, y ninguna ranura, muesca, lengüeta o agujero suelto."""
    bad, P, S = [], {p.id: p for p in m.parts}, {s.id: s for s in m.sticks}
    ids = [j["id"] for j in m.joints]
    if len(set(ids)) != len(ids):
        bad.append(f"uniones repetidas: {sorted({i for i in ids if ids.count(i) > 1})[:5]}")
    if len(P) != len(m.parts) or set(P) & set(S):
        bad.append("piezas con el mismo id")
    for j in m.joints:
        if j["kind"] not in geo.JOINTS or j["glue"] not in geo.GLUES:
            bad.append(f"{j['id']}: tipo o pegamento desconocido")
        for a, o in (("a", "b"), ("b", "a")):
            q = j[a]
            if q["part"] in S:
                continue
            f = [f for f in P[q["part"]].feats if f.id == q["feat"]] if q["part"] in P else []
            if len(f) != 1 or f[0].joint != j["id"] or f[0].mate != j[o]["part"]:
                bad.append(f"{j['id']}: la zona {q} no cuadra")
    for p in m.parts:
        for f in p.feats:
            if f.joint not in ids and not (f.id == "tongue" and not any(p.group == "former" for p in m.parts)):
                bad.append(f"{p.id}.{f.id}: huérfana")
    return bad


def shapes(m):
    """Contornos sanos: antihorarios, sin cruces ni lados mínimos; agujeros dentro y lejos del borde."""
    bad = []
    for p in m.parts:
        for k, C in enumerate([p.out, *p.holes] + ([p.final] if p.final is not None else [])):
            L = np.hypot(*(np.roll(C, -1, 0) - C).T).min()
            if L < 0.05 or crosses(C):
                bad.append(f"{p.id}: contorno {k}: lado de {L:.3f}, {crosses(C)} cruces")
        if geo.area(p.out) <= 0 or any(geo.area(h) >= 0 for h in p.holes):
            bad.append(f"{p.id}: sentido")
        rods = [f for f in p.feats if f.id.startswith("rod_")]
        for k, h in enumerate(p.holes):
            wall = min(ac._seg_dist(np.asarray(h), np.asarray(q), np.roll(q, -1, 0)).min() for q in [p.out] + [q for i, q in enumerate(p.holes) if i != k])
            rod = any(np.hypot(*(f.pts.mean(0) - h.mean(0))) < 0.1 for f in rods)
            if not geo.inside(h, p.out).all() or wall < (0.8 if rod else 1.5):
                bad.append(f"{p.id}: agujero {k} a {wall:.2f} mm")
    return bad


def _plane(p):
    return next(m for s, m in p.place if s in ("R", ""))


def cross(m, b, j, st):
    """2 y 3 en un cruce a media madera: ancho de las dos ranuras y fondos que se tocan."""
    bad, (a, c) = [], (m.part(j[k]["part"]) for k in "ab")
    A, C = _plane(a), _plane(c)
    # recta donde se cruzan los dos planos medios
    na, nc = A[:3, 2], C[:3, 2]
    pa, pc = A[:3, 3] + na * a.tr / 2, C[:3, 3] + nc * c.tr / 2
    d = np.cross(na, nc)
    th = math.asin(min(abs(float(na @ nc)), 1.0))
    O = np.linalg.solve(np.array([na, nc, d]), [na @ pa, nc @ pc, d @ pa])
    d /= np.linalg.norm(d)
    span = {}
    for p, M in ((a, A), (c, C)):
        o, v = np.linalg.solve(M[:3, :3], O - M[:3, 3])[:2], np.linalg.solve(M[:3, :3], d)[:2]
        if abs(v[0]) > 1e-3:
            bad.append(f"{j['id']}: las ranuras no van a plomo ({v[0]:.4f})")
        q = vspan(p, o[0])
        lo = max(q, key=lambda k: k[1] - k[0])
        span[p.id] = (o, v, [((k[0] - o[1]) / v[1], (k[1] - o[1]) / v[1]) for k in q], lo)
    (oa, va, qa, _), (oc, vc, qc, _) = span[a.id], span[c.id]
    ta, tc = np.ravel(qa), np.ravel(qc)
    gap = min(((x - y, x, y) for x in ta for y in tc), key=lambda k: abs(k[0]))
    st["fondo"] = max(st.get("fondo", 0), abs(gap[0]))
    if abs(gap[0]) > 0.05:
        bad.append(f"{j['id']}: los fondos se separan {gap[0]:.3f}")
    for p, q, o, v, t, side in ((a, c, oa, va, gap[1], 0), (c, a, oc, vc, gap[2], 1)):
        f = p.get(j["ab"[side]]["feat"])
        want = q.tr / math.cos(th) + p.tr * math.tan(th) + HOL[p.mat]
        y = o[1] + v[1] * t                                     # el fondo; un poco hacia el lado hueco
        up = 1 if not solid(p, [(o[0], y + 0.4)])[0] else -1
        L, R = (cast(p, (o[0], y + 0.4 * up), (k, 0)) for k in (-1, 1))
        got = L[0] + R[0] if L and R else 0
        if f.kind == "notch" and side == 1:                     # última ranura: abierta por fuera
            got = 2 * L[0]
        st["ancho"] = max(st.get("ancho", 0), abs(got - want))
        if abs(got - want) > 0.05:
            bad.append(f"{j['id']}: ranura de {p.id}: {got:.3f} y no {want:.3f}")
    return bad


def tab(m, b, j, st):
    """2 y 3 en una lengüeta: se lleva a la otra pieza y tiene que caer en su hueco con 0 a 0,3 mm por lado."""
    bad = []
    (a, fa), (c, fc) = ((m.part(j[k]["part"]), m.part(j[k]["part"]).get(j[k]["feat"])) for k in "ab")
    if fa.kind != "tab":
        a, fa, c, fc = c, fc, a, fa
    q = fa.pts
    if ac._seg_dist(q, a.out, np.roll(a.out, -1, 0)).max() > 0.05:
        bad.append(f"{j['id']}: la lengüeta no está en el contorno de {a.id}")
    ma, mc = (next((s.m for s in x.sols if hasattr(s, "m")), None) for x in (a, c))
    if ma is None or mc is None:
        return bad + [f"{j['id']}: una de las dos no tiene sitio en 3D"]
    W = np.array([mc.inv(ma.pos(q[:, 0], q[:, 1], w)) for w in (0.0, a.tr)])          # (2, 4, 3) en el marco de la otra
    dz = np.abs(np.roll(W, -1, 1)[..., 2] - W[..., 2]).mean(0)
    e = (0, 2) if dz[0] + dz[2] > dz[1] + dz[3] else (1, 3)
    pts = []
    for k in e:
        for w in (0, 1):
            P, Q = W[w, k], W[w, (k + 1) % 4]
            pts.append(P + (Q - P) * (c.tr / 2 - P[2]) / (Q[2] - P[2]))
    S = np.array(pts)[:, :2]
    o = S.mean(0)
    S = S[np.argsort(np.arctan2(*(S - o).T[::-1]))]
    reach = W[..., 2]
    if reach.min() > 0.06 or reach.max() < c.tr - 0.06:
        bad.append(f"{j['id']}: la lengüeta no atraviesa {c.id} ({reach.min():.2f} a {reach.max():.2f} de {c.tr})")
    if solid(c, [o])[0]:
        return bad + [f"{j['id']}: la lengüeta cae en la madera de {c.id}"]
    free = 0
    for d in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        wall, half = cast(c, o, d), cast(None, o, d, [S])[0]
        play = wall[0] - half if wall else 99.0
        if play > 0.35:
            free += 1
        elif play < -0.02:
            bad.append(f"{j['id']}: falta sitio {d}: {play:.3f}")
        if play < 5:
            st["holgura"] = max(st.get("holgura", 0), play if play <= 0.35 else 0)
    if free > (1 if fc.kind == "notch" or fa.id == "tongue" else 0):      # la lengüeta del ala son dos costillas pegadas: cada una ve un solo lado
        bad.append(f"{j['id']}: queda floja en {free} lados")
    return bad


def dense(x, step=2.0, e=0.1):
    """Puntos de dentro de un sólido cualquiera (Sol, Shell, Bar, Rod), a `e` mm de su piel."""
    if isinstance(x, v3.Sol):
        return x.sample(step, e)
    if isinstance(x, geo.Shell):
        out = []
        for i in range(len(x.A) - 1):
            n = max(2, int(np.ceil(np.linalg.norm(x.A[i + 1] - x.A[i], axis=1).max() / step)))
            for f in np.linspace(0, 1, n + 1):
                A, B = x.A[i] + (x.A[i + 1] - x.A[i]) * f, x.B[i] + (x.B[i + 1] - x.B[i]) * f
                t = np.linalg.norm(B - A, axis=1)
                k = t > 2.2 * e
                g = (e / np.maximum(t, 1e-9))[:, None]
                out += [(A + (B - A) * g)[k], (A + (B - A) * 0.5)[k], (B + (A - B) * g)[k]]
        return np.vstack(out)
    out = []
    for a, c in zip(x.P[:-1], x.P[1:]):
        a, c = np.asarray(a, float), np.asarray(c, float)
        L = np.linalg.norm(c - a)
        d = (c - a) / L
        T = np.linspace(e, L - e, max(2, int(L / 1.0)))[:, None]
        if isinstance(x, v3.Rod):
            u = np.cross(d, (0, 0, 1.0))
            u /= np.linalg.norm(u)
            v = np.cross(u, d)
            out += [a + d * T + (x.r - e) * (math.cos(q) * u + math.sin(q) * v) for q in np.linspace(0, 2 * np.pi, 13)[:-1]] + [a + d * T]
        else:
            w = x.wide - d * (x.wide @ d)
            w /= np.linalg.norm(w)
            h = np.cross(d, w)
            out += [a + d * T + w * i * (x.b / 2 - e) + h * k * (x.a / 2 - e) for i in (-1, -0.5, 0, 0.5, 1) for k in (-1, 0, 1)]
    return np.vstack(out)


def within(s, P, e=0.1):
    """¿Qué puntos caen dentro de un sólido cualquiera, a más de `e` de su piel? Los que no son tabla, contando cortes de un rayo con su malla."""
    if isinstance(s, v3.Sol):
        return s.inside(P, e)
    V, T, _ = s.mesh()
    k = ((P > V.min(0)) & (P < V.max(0))).all(1)
    d = np.array([0.3021, 0.4177, 0.8569])
    a, b, c = V[T[:, 0]], V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]]
    h = np.cross(d, c)
    det = (b * h).sum(1)
    g = np.abs(det) > 1e-12
    a, b, c, h, det = a[g], b[g], c[g], h[g], det[g]
    for o in ((0, 0, 0), (e, 0, 0), (-e, 0, 0), (0, e, 0), (0, -e, 0), (0, 0, e), (0, 0, -e)):
        i = np.where(k)[0]
        for i0 in range(0, len(i), 400):
            Q = P[i[i0:i0 + 400]] + o
            w = Q[:, None] - a
            u = (w * h).sum(2) / det
            q = np.cross(w, b)
            v, t = (q @ d) / det, (c * q).sum(2) / det
            k[i[i0:i0 + 400]] = ((u >= 0) & (v >= 0) & (u + v <= 1) & (t > 0)).sum(1) % 2 == 1
    return k


def on_grid(G, s, x):
    """Altura n de una cara (estaciones, puntos, (s, x, n)) en (s, x); con x = None, la X de su borde de delante."""
    sa = G[:, 0, 0]
    i = min(max(int(np.searchsorted(sa, s, side="right")) - 1, 0), len(sa) - 2)
    g = G[i] + (G[i + 1] - G[i]) * (s - sa[i]) / (sa[i + 1] - sa[i])
    return float(g[0, 1]) if x is None else float(np.interp(x, g[:, 1], g[:, 2]))


def overlap(m, st, skip=(), step=2.0, e=0.1):
    """4. Nada metido más de 0,1 mm en otra pieza, terminado el avión. No mira plantillas ni cunas."""
    bad, I = [], []
    for p in [*m.parts, *m.sticks]:
        if p.group in ("gauge", "coupon"):
            continue
        for s in p.sols:
            Q = dense(s, step, e)
            if len(Q):
                I.append((p.id, s, Q, Q.min(0) - e, Q.max(0) + e))
    n = 0
    for i, (a, sa, Qa, la, ha) in enumerate(I):
        for k, (c, sc, Qc, lc, hc) in enumerate(I):
            if a == c or not isinstance(sc, v3.Sol) or (la > hc).any() or (lc > ha).any() or (a, c) in skip or (c, a) in skip:
                continue
            q = Qa[((Qa >= lc) & (Qa <= hc)).all(1)]
            n += 1
            if len(q):
                r = int(sc.inside(q, e).sum())
                if r:
                    w = q[sc.inside(q, e)].mean(0)
                    bad.append(f"{a} se mete en {c}: {r} puntos, cerca de {np.round(w, 1).tolist()}")
    st["pares"] = st.get("pares", 0) + n
    return bad


def common(m, b, st=None, skip=()):
    """1 a 4 de §9.1. m = Model; b = balsa_params. st recoge las peores cifras. skip = pares de ids que sí se tocan a propósito."""
    st = {} if st is None else st
    bad = joints(m) + shapes(m)
    for j in m.joints:
        if j["kind"] == "cross":
            bad += cross(m, b, j, st)
        elif j["kind"] == "tab":
            bad += tab(m, b, j, st)
    return bad + overlap(m, st, skip)


# ------------------------------------------------------------------------------------------------ lo propio del ala
class Ref:
    """El ala del diseño, medida con Surf.place y Surf.outline (no con balsa_wing.panel)."""

    def __init__(self, d, S, dz):
        self.S, self.dz, self.g = S, dz, S.dih
        self.c, self.s = math.cos(S.dih), math.sin(S.dih)
        self.C = {}

    def local(self, P):
        """Avión → (s, x, n): largo del ala, X del diseño y altura sobre la línea de diedro."""
        P = self.S.to_flat(np.asarray(P, float) - (0, 0, self.dz))
        y, z = P[:, 1], P[:, 2] - self.S.z0
        return np.c_[y * self.c + z * self.s, P[:, 0], z * self.c - y * self.s]

    def prof(self, s, x, side):
        """Altura n del perfil del diseño (extradós side = 1, intradós 0) en la estación s."""
        k = (round(float(s), 2), bool(side))
        if k not in self.C:
            t = min(max(k[0] * self.c / self.S.L, 0), 1)
            P = self.S.place(t, self.S.outline(t))
            n = len(self.S.af(t)[0])
            Q = P[:n][::-1] if side else np.vstack([P[n - 1:], P[:1]])
            self.C[k] = Q[:, 0], Q[:, 2] - self.S.base(t)
        return float(np.interp(x, *self.C[k]))


def wing(m, d, b, SS, F, z, st):
    bad = []

    def ok(c, what):
        if not c:
            bad.append(what)
    S, I = SS["wing"], m.info["wing"]
    D = Ref(d, S, I["dz"])
    ids = {p.id: p for p in m.parts}
    ribs = [ids[f"rib_{i}"] for i in range(len(I["ribs"]))]
    web, ply, b3 = ids["web"], geo.t_real(b, "ply", 3), geo.t_real(b, "balsa", 3)
    sm = lambda p: float(D.local(geo.at(_plane(p), [[0, 0, p.tr / 2]]))[0, 0])
    skins = [p for p in m.parts if p.group == "skin"]
    shell = {p.id: [D.local(q.reshape(-1, 3)).reshape(q.shape) for q in (p.extra[0].A, p.extra[0].B)] for p in skins}
    e = geo.t_real(b, "balsa", z["e_size"])

    def cover(s, x, side):
        """Alturas (fuera, dentro) de la chapa que tapa (s, x), o None."""
        for p in skins:
            if (p.side > 0) != bool(side):
                continue
            A, B = shell[p.id]
            sa = A[:, len(A[0]) // 2, 0]
            if not sa[0] - 1e-6 <= s <= sa[-1] + 1e-6:
                continue
            i = min(int(np.searchsorted(sa, s, side="right")) - 1, len(sa) - 2)
            f = (s - sa[i]) / (sa[i + 1] - sa[i])
            a, c = A[i] + (A[i + 1] - A[i]) * f, B[i] + (B[i + 1] - B[i]) * f
            if a[0, 1] <= x <= a[-1, 1]:
                return float(np.interp(x, a[:, 1], a[:, 2])), float(np.interp(x, c[:, 1], c[:, 2]))
        return None
    # --- 5. costilla + chapa = perfil
    worst, wskin = 0, 0
    for r in ribs[1:]:
        s, M = sm(r), _plane(r)
        P = r.final
        x0, x1 = P[:, 0].min(), P[:, 0].max()
        ban = [(f.pts[:, 0].min() - 0.1, f.pts[:, 0].max() + 0.1) for f in r.feats if f.kind in ("notch", "slot")]
        for u in np.linspace(x0 + 0.05, x1 - 0.05, 90):
            if any(a <= u <= c for a, c in ban):
                continue
            q = vspan(r, u, P)
            for side, v in ((0, q[0][0]), (1, q[-1][1])):
                w = D.local(geo.at(M, [[u, v, r.tr / 2]]))[0]
                k = cover(s, w[1], side)
                n = w[2]
                if k:
                    wskin = max(wskin, abs(n - k[1]))
                    ok(abs(n - k[1]) < 0.12, f"{r.id}: la chapa queda a {n - k[1]:.2f} de la costilla en x {w[1]:.0f}")
                    n += k[0] - k[1]
                elif cover(s, w[1] + 0.45, side):                # el escalón va 0,3 mm por delante de la chapa, para que entre
                    continue
                dn = n - D.prof(s, w[1], side)
                # sin chapa encima (se acaba a media costilla) la costilla va encogida: vale si la chapa vecina la tapa
                near = k or cover(s - r.tr, w[1], side) or cover(s + r.tr, w[1], side)
                if not k and near:
                    dn = n + (1 if side else -1) * abs(near[0] - near[1]) - D.prof(s, w[1], side)
                    dn = min(dn, n - D.prof(s, w[1], side), key=abs)
                worst = max(worst, abs(dn))
                ok(abs(dn) <= 0.1, f"{r.id}: el perfil sale {dn:+.2f} mm en x {w[1]:.0f}, cara {side}")
    for p in skins:                                              # la cara de fuera de cada chapa, contra el diseño
        A = shell[p.id][0]
        for i in range(len(A)):
            for s, x, n in A[i]:
                dn = (n - D.prof(s, x, int(p.side > 0))) * p.side
                h = D.prof(s, x, 1) - D.prof(s, x, 0)
                worst = max(worst, abs(dn) if h > 2 * e else 0)
                ok(-0.1 <= dn <= (0.1 if h > 2 * e else 1.0), f"{p.id}: cara de fuera a {dn:+.2f} en s {s:.0f} x {x:.0f}")
    st["perfil"] = max(st.get("perfil", 0), worst)
    # desarrollo: los bordes de la plancha miden lo mismo que la chapa ya puesta
    for p in skins:
        A, B = p.extra[0].A, p.extra[0].B
        C = (A + B) / 2
        L = lambda q: float(np.linalg.norm(np.diff(q, axis=0), axis=1).sum())
        s0, s1 = p.span
        xa, xb = p.x_ab
        g = np.linspace(s0, s1, 30)
        for q, f in ((C[:, 0], xa), (C[:, -1], xb)):
            flat = np.array([p.at(s, f(s)) for s in g])
            root = abs(q[0][1]) < 0.1                            # la raíz va oblicua: unas décimas de más o de menos
            dl = L(q) - geo.length(flat)
            ok(abs(dl) <= (0.3 if not root else 0.3 + 25 * D.s), f"{p.id}: borde de {geo.length(flat):.1f} en la plancha y {L(q):.1f} puesta")
        for i in (0, -1):
            s = (s0, s1)[i]
            w = math.dist(p.at(s, xa(s)), p.at(s, xb(s)))
            st["ancho chapa"] = max(st.get("ancho chapa", 0), abs(w - L(C[i])))
            ok(abs(w - L(C[i])) <= 0.3, f"{p.id}: ancho {w:.2f} en la plancha y {L(C[i]):.2f} puesta")
        ok(abs(np.ptp(np.array([p.at(s, (xb if p.id.startswith(('skin_d', 'skin_te_top_2')) else xa)(s)) for s in (s0, s1)])[:, 1])) < max(4.0, 0.02 * (s1 - s0)), f"{p.id}: torcida en la tabla")
    # --- 6. pies en un plano, y torsión
    feet = np.vstack([geo.at(_plane(p), [[u, p.out[:, 1].min(), w] for u in p.out[np.abs(p.out[:, 1] - p.out[:, 1].min()) < 1e-6, 0] for w in (0, p.tr)]) for p in [web, *ribs[1:]]])
    n = np.cross(feet[-1] - feet[0], feet[len(feet) // 2 + 3] - feet[0])
    q = feet - feet.mean(0)
    n = np.linalg.svd(q)[2][-1]
    st["pies"] = max(st.get("pies", 0), float(np.abs(q @ n).max()))
    ok(np.abs(q @ n).max() < 0.05, f"los pies no están en un plano: {np.abs(q @ n).max():.3f}")
    ok(all(len(p.marks) == k for p, k in [(web, 3)] + [(r, 2) for r in ribs[1:]]), "faltan pies o su marca")

    def tilt(r):                                                 # inclinación de la línea media de la costilla
        s, M = sm(r), _plane(r)
        t = s * D.c / S.L
        out = []
        for f in (0.12, 0.62):
            u = S.xle(t) + f * S.chord(t) - r.x0
            v = [k for q in vspan(r, u, r.final) for k in q]
            out.append(D.local(geo.at(M, [[u, (v[0] + v[-1]) / 2, r.tr / 2]]))[0])
        z0 = [S.mid(t, f)[0] for f in (0.12, 0.62)]
        dx = out[1][1] - out[0][1]
        return math.degrees(math.atan2(-(out[1][2] - out[0][2]), dx) - math.atan2(-(z0[1] - z0[0]), 0.5 * S.chord(t))), t
    good = [r for r in ribs[1:] if not any(f.id.startswith("servo") for f in r.feats)]
    (a0, t0), (a1, t1) = tilt(good[0]), tilt(good[-1])
    st["torsion"] = max(st.get("torsion", 0), abs(a1 - a0 - S.tw * (t1 - t0)))
    ok(abs(a1 - a0 - S.tw * (t1 - t0)) <= 0.1, f"torsión de {a1 - a0:.2f}° y no {S.tw * (t1 - t0):.2f}°")
    # --- 7. diedro, con las dos semialas juntas
    R = {s: M for s, M in web.place}
    up = [R[k][:3, 1] for k in "RL"]
    ang = math.degrees(math.acos(min(1.0, float(up[0] @ up[1]))))
    ok(abs(ang / 2 - math.degrees(S.dih)) <= 0.2, f"diedro {ang / 2:.2f}")
    f = web.get("root").pts
    y = geo.at(R["R"], np.c_[np.repeat(f, 2, 0), [0, web.tr] * 2])[:, 1]
    ok(y.min() > ply - 0.02 and y.max() < ply + 0.05 + 2 * web.tr * math.tan(math.radians(abs(z["theta"]))), f"el extremo del alma no apoya plano en R0: {y}")
    r0 = _plane(ribs[0])
    ok(np.allclose(r0[:3, 2], (0, -1, 0), atol=1e-9) and abs(r0[1, 3] - ply) < 1e-9, "R0 no va a plomo en el centro")
    for p in [*m.parts, *m.sticks]:                              # las dos mitades no se pisan
        if p.group != "gauge" and p.group != "rod":
            lo = min(float(s.mesh()[0][:, 1].min()) for s in p.sols)
            ok(lo > -0.15, f"{p.id} pasa al otro lado: {lo:.2f}")
    # --- 8. alerón
    A = I.get("aileron")
    if A:
        L = [p for p in m.parts if p.group == "ctrl"]
        by = {p.id: p for p in L}
        ok([p.id for p in L] == A["pieces"] and A["pieces"][0] == "ail_bot" and A["pieces"][-2:] == ["ail_spar", "ail_top"], f"piezas del alerón: {A['pieces']}")
        h0, h1 = np.array(A["hinge"])
        k = (h1 - h0) / np.linalg.norm(h1 - h0)
        turn = lambda q, deg: h0 + (q - h0) * math.cos(math.radians(deg)) + np.cross(k, q - h0) * math.sin(math.radians(deg)) + np.outer((q - h0) @ k, k) * (1 - math.cos(math.radians(deg)))
        fix = [(p.id, s, dense(s, 1.5, 0.05)) for p in m.parts if p.group in ("rib", "web", "skin") for s in p.sols]
        fix = [(i, s, q[np.linalg.norm(np.cross(q - h0, k), axis=1) < 60]) for i, s, q in fix]
        mov = [(p.id, s, dense(s, 1.5, 0.05)) for p in L for s in p.sols]
        for deg in (-25, -12, 0, 12, 25):                        # los puntos de lo quieto dentro de lo que gira, y al revés
            hit = {}
            for i, s, q in fix:
                for j, u, v in mov:
                    for a, c in ((u, turn(q, -deg)), (s, turn(v, deg))):
                        n = int(within(a, c, 0.05).sum())
                        if n:
                            hit[i, j] = hit.get((i, j), 0) + n
            ok(not hit, f"alerón a {deg}°: {hit}")
        # cerrado: listón y costillitas tocan las dos chapas, por dentro
        sh = {i: [D.local(q.reshape(-1, 3)).reshape(q.shape) for q in (by[i].extra[0].A, by[i].extra[0].B)] for i in ("ail_bot", "ail_top", "ail_spar")}
        inner = lambda i, s, x: on_grid(sh[i][1], s, x)
        front, rear = sh["ail_spar"]                                    # (estaciones, [arriba, abajo], (s, x, n)); front = cara de delante
        for f, g in zip(front, rear):
            for q in (f[0], g[0]):
                dn = q[2] - inner("ail_top", q[0], q[1])
                st["listón"] = max(st.get("listón", 0), abs(dn))
                ok(abs(dn) < 0.12, f"el listón queda a {dn:.2f} de la chapa de arriba en s {q[0]:.0f}")
            x0 = on_grid(sh["ail_bot"][1], f[1, 0], None)        # el canto de la chapa de abajo: el listón apoya justo ahí
            f_ = (x0 - f[1, 1]) / (g[1, 1] - f[1, 1])
            dn = f[1, 2] + (g[1, 2] - f[1, 2]) * f_ - inner("ail_bot", f[1, 0], x0)
            ok(0 <= f_ < 0.5 and abs(dn) < 0.12, f"el listón no apoya en la chapa de abajo en s {f[1, 0]:.0f}: {dn:.2f} ({f_:.2f})")
        for p in L:
            if p.place:
                s, M = sm(p), _plane(p)
                for u in np.linspace(p.get("bot").pts[:, 0].min() + 0.1, p.out[:, 0].max() - 0.1, 9):
                    q = [D.local(geo.at(M, [[u, v, p.tr / 2]]))[0] for v in vspan(p, u)[0]]
                    for w, i in ((q[0], "ail_bot"), (q[1], "ail_top")):
                        dn = w[2] - inner(i, s, w[1])
                        st["costillita"] = max(st.get("costillita", 0), abs(dn))
                        ok(abs(dn) < 0.12, f"{p.id}: a {dn:.2f} de {i}")
        at = sorted(sm(p) for p in L if p.place)
        ok(not at or max(np.diff(at)) <= (55 if z["e_size"] == 1 else 75) + 1e-6, f"costillitas muy separadas: {np.round(at)}")
        if "ail_horn" in by:
            ok(abs(sm(by["ail_horn"]) - m.wing.servo["y"]) < 10 + ply, "la del cuerno no queda frente al brazo del servo")
        ok(A["skin"] == any(p.where.startswith("Delante del alerón") for p in skins), "chapa delante del alerón")
    # --- 9. unión
    Mr = 1.5 * (10 if balsa._acro(m.ctx["raw"]) else 6) * d["mass"]["target_g"] / 1000 * 9.81 * d["wing"]["span"] / 8
    rods = [s for s in m.sticks if s.group == "rod"]
    ok(len(rods) == 2, "dos varillas")
    hold = []
    for q in rods:
        ok(abs(q.P[0][2] - q.P[1][2]) < 1e-9 and np.allclose(q.P[0] * (1, -1, 1), q.P[1]), f"{q.id} no va recta y centrada")
        T = q.P[0] + (q.P[1] - q.P[0]) * np.linspace(0, 1, 1500)[:, None]
        for i, r in enumerate(ribs):
            Q = r.sols[0].m.inv(T)
            Q = Q[(Q[:, 2] > -1e-6) & (Q[:, 2] < r.tr + 1e-6) & (T[:, 1] > 0)]
            if not len(Q):
                ok(i > I["rv"], f"{q.id} no llega a {r.id}")
                continue
            if len(Q) < 3 and i > I["rv"]:
                continue
            H = [h for h in r.holes if geo.inside([Q[len(Q) // 2, :2]], h)[0]]
            room = min(ac._seg_dist(Q[:, :2], h, np.roll(h, -1, 0)).min() for h in H) - q.d / 2 if H else -9
            st["varilla"] = min(st.get("varilla", 9), room)
            ok(H and geo.inside(Q[:, :2], H[0]).all() and room >= 0.02, f"{q.id} en {r.id}: holgura {room:.2f}")
            hold.append(i)
        for p in [web, *(p for p in m.parts if p.id.startswith("web_pack"))]:
            for s in p.sols:
                ok(not s.inside(T, -q.d / 2 + 0.05).any(), f"{q.id} toca {p.id}")
    ok(set(hold) == set(range(I["rv"] + 1)), f"costillas que cruza la varilla: {sorted(set(hold))}")
    Yr = lambda r: geo.at(_plane(r), [[0, 0, r.tr / 2]])[0, 1] / D.c
    arm = Yr(ribs[I["rv"]]) - Yr(ribs[I["r1"]])
    packs = [p for p in m.parts if p.id.startswith("web_pack")]
    ok(len(packs) == I["rv"] and all(p.qty == 4 and len(p.sols) == 2 for p in packs), "refuerzos en todas las bahías hasta Rv")
    hw = min(k[1] - k[0] for u in (sm(ribs[I["r1"]]) - 8, sm(ribs[I["r1"]]) + 8) for k in vspan(web, u, web.final))
    cover_ = sum(float(np.ptp(p.out[:, 0])) for p in packs) / (sm(ribs[I["rv"]]) - ply)
    ok(cover_ > 0.85, f"los refuerzos sólo cubren {cover_:.2f}")
    tau = 1.5 * Mr / arm / ((web.t + 2 * packs[0].t) * hw)
    st["brazo"], st["tau"] = min(st.get("brazo", 999), arm), max(st.get("tau", 0), tau)
    lim = (39.5, 5.15) if packs[0].mat == "ply" else (34.5, 6.15)      # el alto se mide aquí donde es menor
    ok(arm >= lim[0] and tau <= lim[1], f"unión: brazo {arm:.1f}, {tau:.2f} N/mm² en {packs[0].mat}")
    T = I["tongue"]
    ok(T["x0"] <= S.x0 - 1 - ply - 0.5 and T["part"].get("tongue"), "la lengüeta no atraviesa F2")
    # --- 10. cunas
    C = [ids[f"cradle_{k}"] for k in (1, 2, 3)]
    base = []
    for p in C:
        M = _plane(p)
        s = sm(p)
        top = p.out[:, 1].max()
        for u in np.linspace(0.1, p.out[:, 0].max() - 0.1, 25):
            w = D.local(geo.at(M, [[u, vspan(p, u)[0][0], p.tr / 2], [u, top, p.tr / 2]]))
            st["cuna"] = max(st.get("cuna", 0), abs(w[0, 2] - D.prof(s, w[0, 1], 1)))
            ok(abs(w[0, 2] - D.prof(s, w[0, 1], 1)) < 0.1, f"{p.id}: no sigue el perfil")
            base.append(w[1, 2])
            ok(w[1, 2] - w[0, 2] >= 14.9, f"{p.id}: muy baja")
    ok(np.ptp(base) < 0.05, f"las cunas no apoyan en la misma mesa: {np.ptp(base):.3f}")
    # --- tapas: a ras por fuera con la chapa, dentro de la muesca, apoyadas en el alma
    hc, wc = z["cap"]
    for nm, side in (("cap_top", 1), ("cap_bot", 0)):
        q = next(s for s in m.sticks if s.id == nm)
        L = D.local(q.P)
        for r in ribs[1:I["cap_last"] + 1]:
            s = sm(r)
            x, n = np.interp(s, L[:, 0], L[:, 1]), np.interp(s, L[:, 0], L[:, 2]) + (hc / 2) * (1 if side else -1)
            k = cover(s, x - 0.3, side)
            ok(k is None or abs(k[1] - n) < 0.1, f"{nm} en {r.id}: la chapa no apoya en la tapa ({k and k[1] - n})")
            o = np.linalg.solve(_plane(r)[:3, :3], geo.at(np.eye(4), [m.wing.world(s, x, n - (hc - 0.3) * (1 if side else -1))])[0] - _plane(r)[:3, 3])[:2]
            a, c = cast(r, o, (-1, 0)), cast(r, o, (1, 0))
            w = a[0] + c[0]
            slot = r.get("web").w if any(f.id == "web" for f in r.feats) else 0
            ok(wc <= w and abs(w - max(wc + 0.1, slot)) <= 0.06, f"muesca de {nm} en {r.id}: {w:.2f}")
    # --- servo: el hueco que promete, libre
    v = I["servo"]
    if v:
        p, r = ids["servo_frame"], [ids[f"rib_{i}"] for i in v["ribs"]]
        H = np.ptp(p.holes[0], axis=0)
        body = 12.2 if v["big"] else 7.75
        ok(H[0] >= (33 if v["big"] else 24) - 0.01 and H[1] >= 24 - 0.01, f"hueco del servo {H}")
        c = p.holes[0][np.isin(np.round(p.holes[0][:, 1], 3), np.round([p.holes[0][:, 1].min()], 3))][:, 0]
        for u in np.linspace(c.min(), c.max(), 9):
            w = D.local(geo.at(_plane(p), [[u, 0, 0]]))[0]
            room = D.prof(w[0], w[1], 1) - w[2]
            st["servo"] = min(st.get("servo", 99), room - body)
            ok(room >= body, f"el servo no cabe: {room:.1f} mm de alto y pide {body}")
        ok(D.local(geo.at(_plane(p), [[u, y, 0] for u in (1, p.out[:, 0].max() - 1) for y in (0, 10)]))[:, 2].min() > -99, "")
    # --- envergadura
    Y = max(float(s.mesh()[0][:, 1].max()) for p in m.parts if p.group == "rib" for s in p.sols)
    st["envergadura"] = max(st.get("envergadura", 0), abs(2 * Y - d["wing"]["span"]))
    ok(abs(2 * Y - d["wing"]["span"]) < 6, f"envergadura {2 * Y:.0f}")
    g = sum(p.mass() * p.qty for p in m.parts if p.group != "gauge") + sum(s.mass() * s.qty for s in m.sticks)
    area = 2 * S.L * (S.cr + S.ct) / 2 / 1e4 if not S.multi else sum((a[1] + c[1]) * (c[0] - a[0]) for a, c in zip(S.nodes[:-1], S.nodes[1:])) / 1e4
    st["g"], st["g/dm2"] = round(g, 1), round(g / area, 1)
    ok(4.5 <= g / area <= 12, f"ala de {g:.0f} g, {g / area:.1f} g/dm²")
    return bad


def make(raw):
    """El ala sola como Model, o None si el avión no sale."""
    r, d, b, SS, F, z = balsa._check(raw)
    if not r["ok"]:
        return None
    ctx = dict(fb._ctx(), raw=raw, acro=balsa._acro(raw), size=z)
    m = geo.Model(warns=ctx["warns"])
    w = bw._Wing(d, b, SS, F, ctx)
    m.add("wing", w.make())
    m.wing, m.ctx, m.args = w, ctx, (d, b, SS, F, z)
    return m


def design(t, z="def"):
    return json.load(open(os.path.join(ROOT, "docs", "avion", "tests", "designs", t + ".json"), encoding="utf-8"))["designs"][z]


def variant(t, **k):
    raw = json.loads(json.dumps(design(t)))
    for a, v in k.items():
        s, f = a.split("__") if "__" in a else (a, None)
        raw.setdefault(s, {})
        if f:
            raw[s][f] = v
        else:
            raw[s] = v
    return raw


def broken():
    """Fallos provocados en el entrenador: cada uno tiene que saltar. Devuelve los que se cuelan."""
    def near(P, q, d):                                           # mueve los vértices de P que caen a menos de 0,02 de los puntos q
        for v in np.atleast_2d(q):
            k = np.hypot(*(P - v).T) < 0.08
            assert k.any()
            P[k] += d

    def web_slot(m):
        w = m.part("web")
        near(w.out, w.get("r4").pts[2:], (0.15, 0))

    def rib_deep(m):
        r = m.part("rib_4")
        near(r.out, r.get("web").pts[1:3], (0, -0.2))

    def orphan(m):
        m.joints.pop(next(i for i, j in enumerate(m.joints) if j["kind"] == "cross"))

    def spar(m):
        m.part("rear_spar").frames[0][0].O[0] -= 0.6

    def rod(m):
        next(s for s in m.sticks if s.id == "rod_1").P[:, 2] += 0.4

    def cradle(m):
        m.part("cradle_2").out[:, 1] += 0.2

    def foot(m):
        r = m.part("rib_6")
        r.out[r.out[:, 1] < r.out[:, 1].min() + 0.01, 1] += 0.3

    def frame(m):
        r = m.part("rib_7")
        near(r.out, r.get("servo_1").pts[:2], (0.45, 0))

    def skin(m):
        m.part("skin_d_top").extra[0].B[:, :, 2] -= 0.4

    def nose(m):
        r = m.part("rib_5")
        r.final[(r.final[:, 1] > 8) & (r.final[:, 0] < 40), 1] += 0.3
    def ail_front(m):                                            # la chapa de abajo, demasiado adelante: al bajar toca
        x = m.part("ail_bot").extra[0]
        x.A[:, 0, 0] -= 5.5
        x.B[:, 0, 0] -= 5.5

    def ail_spar(m):
        m.part("ail_spar").extra[0].A[:, 0, 2] += 0.3

    def ail_rib(m):
        r = m.part("ail_rib_2")
        r.out[r.out[:, 1] > np.median(r.out[:, 1]), 1] -= 0.3
    out = []
    for f in (web_slot, rib_deep, orphan, spar, rod, cradle, foot, frame, skin, nose, ail_front, ail_spar, ail_rib):
        m = make(design("trainer"))
        f(m)
        bad = common(m, m.args[1]) + wing(m, *m.args, {})
        print(f"   {f.__name__:9s} {len(bad)} avisos: {bad[0][:110] if bad else 'SE CUELA'}")
        if not bad:
            out.append(f.__name__)
    return out


if __name__ == "__main__":
    only = [a for a in sys.argv[1:] if a in YES7]
    units = [a for a in sys.argv[1:] if a in ("mm", "in")] or ["mm", "in"]
    fails, n, T0 = 0, 0, time.time()
    J = [] if "raros" in sys.argv else [(f"{u} {t} {z}", dict(design(t, z), balsa={"units": u})) for u in units for t in only or YES7 for z in ("min", "def", "max")]
    if not only:
        J += [("grosores medidos", variant("trainer", balsa={"real": {"balsa1": 1.15, "balsa2": 2.2, "balsa3": 2.7, "ply3": 2.75}})),
              ("contrachapado grueso", variant("bush", balsa={"real": {"ply3": 3.4, "balsa3": 3.3}})),
              ("incidencia 2°", variant("trainer", wing__incidence=2.0)), ("sin alerones", variant("stol", wing__ailerons={"on": False})),
              ("punta en flecha", variant("trainer", wing__tip="raked")), ("punta redonda", variant("trainer", wing__tip="round")),
              ("diedro 7°", variant("trainer", wing__dihedral=7.0)), ("diedro 0°", variant("trainer", wing__dihedral=0.0)),
              ("flecha", variant("sport", wing__sweep=60.0)),
              ("por tramos", variant("trainer", wing__shape="panels", wing__panels=[{"y": 250.0, "chord": 190.0, "x": 1.0, "dihedral": 3.0}])),
              ("alerón corto", variant("trainer", wing__ailerons={"on": True, "start": 0.72, "end": 0.95, "hinge": 0.75, "gap": 0.8})),
              ("alerón entero", variant("trainer", wing__ailerons={"on": True, "start": 0.05, "end": 1.0, "hinge": 0.7, "gap": 0.8}))]
    if "corto" in sys.argv:
        J = [q for q in J if q[0].startswith("mm") or not q[0].startswith("in ")]
    for name, raw in J:
        t0, m = time.time(), make(raw)
        if m is None:
            print(f"{name:24s} no sale: {balsa.support(raw)['why'][0]['code']}")
            continue
        dt, st = time.time() - t0, {}
        bad = common(m, m.args[1], st) + wing(m, *m.args, st)
        n += 1
        fails += bool(bad)
        print(f"{name:24s} {len(m.parts)} piezas, {len(m.joints)} uniones, {dt:.2f} s ·", ", ".join(f"{k} {v:.2f}" if isinstance(v, float) else f"{k} {v}" for k, v in st.items()))
        for q in bad[:8]:
            print("   MAL", q)
        if len(bad) > 8:
            print(f"   … y {len(bad) - 8} más")
    if "avion" in sys.argv:                                      # el avión entero, cuando estén el cuerpo y la cola
        for t in only or YES7:
            _, m = balsa.full(dict(design(t), balsa={"units": units[0]}))
            st = {}
            bad = common(m, balsa.balsa_params(dict(balsa={"units": units[0]})), st)
            fails += bool(bad)
            print(f"avión {t}: {len(m.parts)} piezas · {st}")
            for q in bad[:12]:
                print("   MAL", q)
    if not only or "rotos" in sys.argv:
        print("fallos provocados:")
        fails += len(broken())
    print(f"{n} alas en {time.time() - T0:.0f} s:", "TODO BIEN" if not fails else f"{fails} CON FALLOS")
    sys.exit(bool(fails))
