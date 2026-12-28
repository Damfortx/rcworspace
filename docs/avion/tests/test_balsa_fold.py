"""BALSA, armado paso a paso (balsa_spec.md §7): lo que devuelve mech3d/balsa_fold.py, comprobado con otra cuenta (sólo con el JSON y con `model3d`).

  .venv/bin/python docs/avion/tests/test_balsa_fold.py [mm|in] [i/n]     los 14 casos que salen (los dos sistemas si no se dice), en trozos
  .venv/bin/python docs/avion/tests/test_balsa_fold.py muestra           la muestra de E1
  .venv/bin/python docs/avion/tests/test_balsa_fold.py mutants           errores a propósito: los tiene que ver todos
  .venv/bin/python docs/avion/tests/test_balsa_fold.py ui [URL]          la página (foldlab.js) en móvil y en computador, de principio a fin
  .venv/bin/python docs/avion/tests/test_balsa_fold.py texts [archivo]   todos los textos que salen en los 28 casos
Invariantes: (1) pieza + M = model3d a 0,1 mm (laterales curvados en franjas: 1 mm); (2) todas las copias, en un paso y sólo uno; (3) cada pieza se une a algo
ya puesto o es la primera de su grupo; (4) entra por `dir` sin atravesar lo que ya está; (5) el orden de §7; (6) las dos partes de cada unión se tocan."""
import copy, json, os, re, sys, time

sys.dont_write_bytecode = True
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [ROOT, os.path.join(HERE, "balsa")]
import numpy as np  # noqa: E402

CASES = [(t, "def") for t in ("trainer", "trainer_low", "sport", "stol", "glider", "motoglider", "bush")] + [(t, "max") for t in ("trainer", "trainer_low", "sport", "stol", "bush")] + [
    (t, "min") for t in ("trainer_low", "bush")]
ORDER = ["web", "ribs", "root", "rear", "top", "flip", "bot", "left", "join", "centre", "tips", "ail", "ail_l", "ail2", "side1", "formers", "side2", "plates", "floor", "roof", "mount", "stab", "fin", "ctrl",
         "film", "gear", "balance"]
FLAT, CURVE, TOUCH, HIT, THIN = 0.1, 1.0, 1.5, 0.004, 0.35      # (HIT: una costilla que entra al revés sólo choca en los 3 mm del alma: menos del 1 % de sus puntos)


# ------------------------------------------------------------------------------------------------------------ geometría propia
def seg(P, A, B):
    """Distancia de cada punto P (n, k) al segmento más cercano A–B (m, k)."""
    out = np.full(len(P), 1e9)
    d = B - A
    dd = np.maximum((d * d).sum(1), 1e-12)
    for i in range(0, len(P), 400):
        Q = P[i:i + 400, None]
        t = np.clip(((Q - A) * d).sum(2) / dd, 0, 1)
        out[i:i + 400] = np.sqrt((((A + d * t[..., None]) - Q) ** 2).sum(2)).min(1)
    return out


def pip(Q, R):
    """¿Dentro del anillo R? (par-impar)"""
    A, B = np.asarray(R, float), np.roll(np.asarray(R, float), -1, 0)
    c = np.zeros(len(Q), bool)
    for a, b in zip(A, B):
        k = (a[1] > Q[:, 1]) != (b[1] > Q[:, 1])
        c ^= k & (Q[:, 0] < (b[0] - a[0]) * (Q[:, 1] - a[1]) / (b[1] - a[1] if b[1] != a[1] else 1e-12) + a[0])
    return c


def turn(p, q, w, deg):
    u = np.array([q[0] - p[0], q[1] - p[1], 0.0])
    u /= np.linalg.norm(u)
    a = np.radians(deg)
    R = np.cos(a) * np.eye(3) + np.sin(a) * np.array([[0, -u[2], u[1]], [u[2], 0, -u[0]], [-u[1], u[0], 0]]) + (1 - np.cos(a)) * np.outer(u, u)
    o = np.array([p[0], p[1], w])
    M = np.eye(4)
    M[:3, :3], M[:3, 3] = R, o - R @ o
    return M


class Body:
    """Copia ya montada, leída del JSON: caras (con su matriz), pies y paso."""

    def __init__(self, part, c):
        T, todo = {part["root"]: np.eye(4)}, list(part["hinges"])
        while todo:
            n = len(todo)
            for h in list(todo):
                if h["a"] in T:
                    T[h["b"]] = T[h["a"]] @ turn(h["p"], h["q"], h["w"], h["angle"])
                    todo.remove(h)
            assert len(todo) < n, "pliegues sin raíz"
        self.part, self.c, self.id, self.step, self.aux = part, c, c["id"], c["step"], part["aux"]
        self.M = np.array(c["M"], float).reshape(4, 4)
        self.F = [(self.M @ T[f["id"]], [np.array(r, float) for r in [f["outline"], *f["holes"]]], f["w"]) for f in part["facets"]]
        self.id2 = {f["id"]: self.M @ T[f["id"]] for f in part["facets"]}
        V = np.vstack([np.c_[C[0], np.full(len(C[0]), h)] @ W[:3, :3].T + W[:3, 3] for W, C, w in self.F for h in w])
        self.lo, self.hi = V.min(0), V.max(0)
        self.dir = np.array(c["dir"], float)
        self.feet = [np.array(s["outline"], float) for s in part["strips"]]

    def edges(self):
        """Aristas de las dos caras (A, B) en el avión."""
        A, B = [], []
        for W, C, w in self.F:
            for r in C:
                for h in w:
                    P = np.c_[r, np.full(len(r), h)] @ W[:3, :3].T + W[:3, 3]
                    A.append(P)
                    B.append(np.roll(P, -1, 0))
        return np.vstack(A), np.vstack(B)

    def sample(self, n=60):
        """Puntos del corazón de la madera."""
        out = []
        for W, C, w in self.F:
            lo, hi = C[0].min(0), C[0].max(0)
            h = max(1.0, np.sqrt(np.prod(hi - lo) * len(self.F) / n / 4))
            g = [np.arange(lo[i] + h / 3, hi[i], h) if hi[i] - lo[i] > h else np.array([(lo[i] + hi[i]) / 2]) for i in (0, 1)]
            Q = np.stack(np.meshgrid(*g), -1).reshape(-1, 2)
            k = pip(Q, C[0])
            for r in C[1:]:
                k &= ~pip(Q, r)
            Q = Q[k]
            if len(Q):
                Q = Q[seg(Q, np.vstack(C), np.vstack([np.roll(r, -1, 0) for r in C])) > min(0.8, h / 4)]
            out.append(np.c_[Q, np.full(len(Q), sum(w) / 2)] @ W[:3, :3].T + W[:3, 3])
        P = np.vstack(out)
        return P[np.unique((np.arange(min(len(P), n)) * 0.6180339887 % 1 * len(P)).astype(int))] if len(P) else P

    def inside(self, P, e=0.35):
        r = np.zeros(len(P), bool)
        box = ((P > self.lo - 1) & (P < self.hi + 1)).all(1)
        if not box.any():
            return r
        for W, C, w in self.F:
            k = np.where(box & ~r)[0]
            q = (P[k] - W[:3, 3]) @ W[:3, :3]
            z = (q[:, 2] > w[0] + e) & (q[:, 2] < w[1] - e)
            k, q = k[z], q[z, :2]
            if len(k):
                i = pip(q, C[0])
                for h in C[1:]:
                    i &= ~pip(q, h)
                if i.any():
                    i[i] = seg(q[i], np.vstack(C), np.vstack([np.roll(h, -1, 0) for h in C])) > e
                r[k[i]] = True
        return r


class Mesh:
    """Lámina, listón o varilla: ¿dentro? contando cortes de un rayo con la malla cerrada."""
    RAY = np.array([0.3021, 0.4177, 0.8569])

    def __init__(self, x):
        V, T = np.array(x["mesh"]["v"], float).reshape(-1, 3), np.array(x["mesh"]["i"]).reshape(-1, 3)
        self.id, self.step, self.lo, self.hi = x["id"], x["step"], V.min(0), V.max(0)
        self.tri = V[T]

    def inside(self, P):
        r = np.zeros(len(P), bool)
        k = np.where(((P > self.lo + 0.2) & (P < self.hi - 0.2)).all(1))[0] if np.ptp([self.lo, self.hi], axis=0).min() > 0.5 else np.array([], int)
        if not len(k):
            return r
        a, b, c = self.tri[:, 0], self.tri[:, 1] - self.tri[:, 0], self.tri[:, 2] - self.tri[:, 0]
        d = self.RAY / np.linalg.norm(self.RAY)
        h = np.cross(d, c)
        det = (b * h).sum(1)
        good = np.abs(det) > 1e-9
        a, b, c, h, det = a[good], b[good], c[good], h[good], det[good]
        for i in k:
            s = P[i] - a
            u = (s * h).sum(1) / det
            q = np.cross(s, b)
            v = (q @ d) / det
            t = (c * q).sum(1) / det
            r[i] = bool(((u >= 0) & (v >= 0) & (u + v <= 1) & (t > 0)).sum() % 2)
        return r


# ------------------------------------------------------------------------------------------------------------ comprobaciones
def step_ail(by, X):
    return [i for i in [*by, *X] if re.match(r"(x_)?ail_", i)]


def check(R, pl, src=None):
    """→ (fallos, medidas). R = respuesta del armado; pl = planos."""
    bad, st = [], {"flat": 0.0, "curve": 0.0, "joint": 0.0, "hit": 0.0, "hit_id": ""}
    ok = lambda c, t: bad.append(t) if not c else None
    B = [Body(p, c) for p in R["parts"] for c in p["copies"]]
    by = {b.id: b for b in B}
    X = {e["id"]: e for e in R["extras"]}
    steps = {s["n"]: s for s in R["steps"]}
    ok(len(by) == len(B), "copias con el mismo nombre")
    ok(not R.get("debug"), f"avisos: {R.get('debug')}")
    # ---- 1. pieza + M = model3d
    m3 = {q["id"]: q for q in pl["model3d"]}
    groups = {}
    for b in B:
        if not b.aux:
            groups.setdefault(b.id.split(".")[0], []).append(b)
    for i, L in groups.items():
        if i not in m3:
            bad.append(f"{i}: no está en model3d")
            continue
        curved = any(b.part["hinges"] for b in L) or i.startswith(("deck_", "side", "doubler"))      # (casi recto: una sola franja)
        E = np.array(m3[i]["e"], float).reshape(-1, 6)
        V = E.reshape(-1, 3)                                     # los extremos de las aristas son vértices de verdad del contorno
        A, Z = (np.vstack(q) for q in zip(*(b.edges() for b in L)))
        thin = THIN
        if L[0].feet:                                            # (si la vista 3D enseña los pies, como en la muestra, cuentan)
            W, _, w = L[0].F[0]
            P = np.vstack([np.c_[f, np.full(len(f), h)] for b in L for f in b.feet for h in w])
            Q = P @ W[:3, :3].T + W[:3, 3]
            if seg(Q, E[:, :3], E[:, 3:]).max() < 0.5:
                thin = 1e9
                A = np.vstack([A, *(np.c_[f, np.full(len(f), h)] @ W[:3, :3].T + W[:3, 3] for f in L[0].feet for h in w)])
                Z = np.vstack([Z, *(np.c_[np.roll(f, -1, 0), np.full(len(f), h)] @ W[:3, :3].T + W[:3, 3] for f in L[0].feet for h in w)])
        # cada vértice de la vista 3D, en un borde de la pieza; y al revés cada vértice de la pieza, en una arista de la vista (que se dibuja con menos
        # puntos: foam_v3._thin, hasta THIN mm)
        d = max(float(seg(V, A, Z).max()), float(seg(A, E[:, :3], E[:, 3:]).max()) - thin)
        st["curve" if curved else "flat"] = max(st["curve" if curved else "flat"], d)
        ok(d <= (CURVE if curved else FLAT) + 0.05, f"{i}: se aparta {d:.2f} mm de model3d")      # (model3d llega redondeado a 0,1)
    for i in m3:
        ok(i in groups or "x_" + i in X, f"{i}: está en model3d y no en el armado")
    # ---- 2. copias, pasos y cantidades
    seen = {}
    for s in R["steps"]:
        for c in s["copies"]:
            seen.setdefault(c, []).append(s["n"])
    for b in B:
        ok(seen.get(b.id) == [b.step], f"{b.id}: sale en los pasos {seen.get(b.id)} y dice {b.step}")
    ok(set(seen) == set(by), "copias que no existen en los pasos")
    for p in R["parts"]:
        q = next((q for q in pl["parts"] if q["id"] == p["id"]), None)
        ok(q is not None, f"{p['id']}: no está en los planos")
        if q:
            ok(len(p["copies"]) == q["qty"] or p["aux"], f"{p['id']}: {len(p['copies'])} copias y el plano pide {q['qty']}")
            ok(p["num"] == q["num"], f"{p['id']}: otro número")
    for q in pl["parts"]:
        ok(any(p["id"] == q["id"] for p in R["parts"]) or any(e["id"].startswith("x_" + q["id"]) for e in R["extras"]) or q["group"] in ("gauge", "coupon"), f"{q['id']}: no sale en el armado")
    for q in pl["sticks"]:
        ok(any(e["id"] in ("x_" + q["id"], "x_" + q["id"] + "_R") for e in R["extras"]), f"{q['id']}: el listón no sale en el armado")
    # ---- 5. orden
    ks = [s["key"] for s in R["steps"]]
    ok([s["n"] for s in R["steps"]] == list(range(1, len(ks) + 1)), "pasos sin numerar seguidos")
    ok(all(k in ORDER for k in ks) and [ORDER.index(k) for k in ks] == sorted(ORDER.index(k) for k in ks) and len(set(ks)) == len(ks), f"orden de los pasos: {ks}")
    n_of = {s["key"]: s["n"] for s in R["steps"]}
    for i, k in (("web_R", "web"), ("rib_1_R", "ribs"), ("rib_0_R", "root"), ("web_pack_1_R", "root"), ("rib_1_L", "left"), ("side_R", "side1"), ("side_L", "side2")):
        if i in by:
            ok(by[i].step == n_of.get(k), f"{i} no va en el paso «{k}»")
    for i in step_ail(by, X):
        ok((by[i].step if i in by else X[i]["step"]) == n_of.get("ail2" if "top" in i or "ail" not in n_of else "ail_l" if i.endswith("_L") else "ail"), f"{i}: el alerón se hace de dentro afuera")
    for i, k in (("x_rod_1", "join"), ("x_cap_top_R", "rear"), ("x_cap_bot_R", "flip"), ("x_skin_d_top_R", "top"), ("x_skin_d_bot_R", "bot"), ("x_skin_d0_bot_R", "centre")):
        if i in X:
            ok(X[i]["step"] == n_of.get(k), f"{i} no va en el paso «{k}»")
    trims = {p["trim"] for p in R["parts"] if p["strips"]}
    ok(trims <= {n_of.get("flip")}, f"los pies se cortan en {trims}")
    # ---- 6. uniones
    link = {b.id: set() for b in B}
    link.update({e: set() for e in X})
    letter = {}
    for j in R["joints"]:
        P = []
        for s in "ab":
            e = j[s]
            if e["copy"] not in by or e["facet"] not in by[e["copy"]].id2:
                bad.append(f"{j['id']}: {e['copy']} no existe")
                break
            b = by[e["copy"]]
            W = b.id2[e["facet"]]
            Q = np.array(e["pts"], float)
            P.append(Q @ W[:3, :3].T + W[:3, 3])
            ok(np.isfinite(Q).all() and len(Q) >= 2, f"{j['id']}: sin línea")
            lo, hi = np.min([np.vstack(C).min(0) for _, C, _ in b.F], 0), np.max([np.vstack(C).max(0) for _, C, _ in b.F], 0)
            ok((Q[:, :2] > lo - 4).all() and (Q[:, :2] < hi + 4).all(), f"{j['id']}: la marca se sale de {b.id}")
        if len(P) < 2:
            continue
        d = max(seg(P[0], P[1][:-1], P[1][1:]).max(), seg(P[1], P[0][:-1], P[0][1:]).max())
        st["joint"] = max(st["joint"], float(d))
        ok(d <= TOUCH, f"{j['id']} ({j['what']}): las dos partes quedan a {d:.1f} mm")
        a, b = j["a"]["copy"], j["b"]["copy"]
        ok(j["step"] >= max(by[a].step, by[b].step), f"{j['id']}: se pega antes de que lleguen las piezas")
        ok(j["id"] in steps[j["step"]]["joints"], f"{j['id']}: no está en su paso")
        letter.setdefault(j["letter"], set()).add((j["what"], j["kind"]))
        link[a].add(b)
        link[b].add(a)
        if "with" in j:
            ok(j["with"] in X, f"{j['id']}: {j['with']} no existe")
            if j["with"] in X:
                link[a].add(j["with"])
                link[j["with"]].add(a)
    for j in pl["joints"]:                                       # lámina con lámina (chapas y listón del alerón): no llevan letra, pero en los planos van pegadas
        for sd in ("_R", "_L"):
            a, b = ("x_" + j[k]["part"] + sd for k in "ab")
            if a in X and b in X:
                link[a].add(b)
                link[b].add(a)
    ok(all(len(v) == 1 for v in letter.values()), f"letra con dos significados: {[v for v in letter.values() if len(v) > 1][:2]}")
    # ---- 3. cada pieza, unida a algo ya puesto (o con las de su paso, hasta algo ya puesto); la primera de cada grupo no
    wing_step = n_of.get("mount", 99)
    step = {**{b.id: b.step for b in B}, **{e: X[e]["step"] for e in X}}
    low = {c["id"] for p in R["parts"] for c in p["copies"] if p["id"].startswith("gear_plate") and c["side"]}      # placas del tren bajo el ala baja: son del ala
    zone = lambda i: "wing" if i in low or re.match(r"(x_)?(web|rib|rear|skin|cap|le|rod|servo_frame|clamp|tip|gusset|ail|cradle|gauge)", i) else "body"
    group = lambda i: "left" if zone(i) == "wing" and step[i] == n_of.get("left") else "ail" + i[-2:] if step[i] in (n_of.get("ail"), n_of.get("ail_l")) else zone(i)      # (cada alerón se hace aparte)
    first = {}
    for i in sorted(step, key=lambda i: (step[i], i)):
        if i in by and by[i].aux or X.get(i, {}).get("group") in ("motor", "prop"):
            continue
        first.setdefault(group(i), step[i])
    for n in steps:
        new = [i for i in step if step[i] == n and not (i in by and by[i].aux) and X.get(i, {}).get("group") not in ("motor", "prop") and first.get(group(i)) != n]
        base = {i for i in step if step[i] < n}
        done, more = set(), True
        while more:
            more = [i for i in new if i not in done and link[i] & (base | done)]
            done |= set(more)
        for i in new:
            ok(i in done, f"{i}: en el paso {n} no se une a nada de lo que ya está")
    hold = [i for i in link if not (i in by and by[i].aux) and X.get(i, {}).get("group") not in ("motor", "prop")]
    seen2, todo = set(), hold[:1]
    while todo:
        i = todo.pop()
        if i not in seen2:
            seen2.add(i)
            todo += list(link[i])
    ok(not set(hold) - seen2 or not any(zone(i) == "body" for i in hold), f"sueltas al final: {sorted(set(hold) - seen2)[:6]}")
    # ---- 4. por dónde entra
    far = np.r_[2.0, 4.0, np.arange(7.0, 161.0, 3.0)]
    ME = [Mesh(e) for e in R["extras"] if e["group"] not in ("motor", "prop")]

    def hits(P, d, others):
        if not len(P):
            return 0.0, ""
        now = np.zeros(len(P), bool)
        for o in others:
            now |= o.inside(P)
        k = (np.arange(len(P)) * 0.618 % 1) * 2.5
        Q = (P[None] + (far[:, None] + k)[..., None] * d).reshape(-1, 3)
        r, who = np.zeros(len(P), bool), {}
        lo, hi = Q.min(0), Q.max(0)
        for o in others:
            if (o.lo < hi).all() and (o.hi > lo).all():
                h = o.inside(Q).reshape(len(far), -1).any(0) & ~now
                if h.any():
                    who[o.id] = float(h.mean())
                r |= h
        return float(r.mean()), str({k: round(v, 3) for k, v in sorted(who.items(), key=lambda q: -q[1])[:3]})
    for b in B:
        if b.aux:
            continue
        # el ala se arma aparte: mientras tanto, el cuerpo no la ve
        wing = zone(b.id) == "wing"
        O = [o for o in B if not o.aux and o.step < b.step and (wing and zone(o.id) == "wing" or not wing and (zone(o.id) == "body" or b.step > wing_step))]
        O += [o for o in ME if o.step < b.step and (wing and zone(o.id) == "wing" or not wing and (zone(o.id) == "body" or b.step > wing_step))]
        if "ail_" in b.id:                                       # la chapa de abajo del alerón ya está en la mesa (en su paso llega la primera)
            O += [o for o in ME if o.step == b.step and X[o.id].get("first")]
        h, who = hits(b.sample(600), b.dir, O)
        if h > st["hit"]:
            st.update(hit=h, hit_id=f"{b.id} {who}")
        ok(h <= HIT, f"{b.id}: al entrar por {b.dir.round(2).tolist()} atraviesa lo ya puesto ({100 * h:.1f} %) {who}")
    for s in R["steps"]:
        for m in s.get("moves", []) + s.get("slides", []):
            ids = set(m["copies"])
            ok(ids <= set(by), f"paso {s['n']}: mueve copias que no existen")
            O = [o for o in B if o.id not in ids and not o.aux and o.step <= s["n"]]
            P = np.vstack([by[i].sample(30) for i in m["copies"] if i in by])
            h, who = hits(P, np.array(m["dir"], float), O)
            if h > st["hit"]:
                st.update(hit=h, hit_id=f"paso {s['n']} {who}")
            ok(h <= 0.1, f"paso {s['n']}: el conjunto atraviesa lo ya puesto ({100 * h:.0f} %) {who}")
    if "mount" in n_of:
        ok({i for m in steps[n_of["mount"]].get("moves", []) for i in m["copies"]} == {b.id for b in B if zone(b.id) == "wing" and not b.aux}, "al montar el ala no llegan todas sus piezas")
    # ---- textos
    for s in R["steps"]:
        t = s["title"] + " " + s["text"] + " " + s["wait"]
        ok(s["title"] and s["text"] and not re.search(r"[{}]|None|nan|\bgarantiz", t), f"paso {s['n']}: texto raro: {t[:80]}")
        ok(len(s["text"]) <= 320, f"paso {s['n']}: texto largo ({len(s['text'])})")
    for e in R["extras"]:
        ok(e["step"] in steps and ("with" not in e or e["with"] in by), f"{e['id']}: paso o compañera que no existe")
    return bad, st


def case(name, size, units):
    from mech3d import balsa
    raw = json.load(open(os.path.join(HERE, "designs", name + ".json"), encoding="utf-8"))["designs"][size]
    raw = dict(raw, build={"method": "balsa"}, balsa={"units": units})
    return (*balsa.full(raw), raw)


def run(tag, pl, m, raw=None, budget=3.0):
    from mech3d import balsa_fold as bf
    t = time.process_time()
    R = bf.fold(pl, m, raw)
    t = time.process_time() - t
    s = json.dumps(R, ensure_ascii=False, separators=(",", ":"))
    bad, st = check(json.loads(s), pl)
    if t > budget:
        bad.append(f"tarda {t:.1f} s")
    if len(s) > 2e6:
        bad.append(f"pesa {len(s) / 1e6:.1f} MB")
    print(f"{'MAL ' if bad else 'bien'} {tag}: {len(R['parts'])} piezas, {sum(len(p['copies']) for p in R['parts'])} copias, {len(R['extras'])} mallas, {len(R['joints'])} uniones, {len(R['steps'])} pasos · "
          f"plana {st['flat']:.2f} · curva {st['curve']:.2f} · unión {st['joint']:.2f} mm · roce al entrar {100 * st['hit']:.1f} % {st['hit_id'][:60]} · {t:.2f} s · {len(s) / 1e6:.2f} MB")
    for b in bad[:14]:
        print("     ✗", b)
    if len(bad) > 14:
        print(f"     … y {len(bad) - 14} más")
    return R, bad


def mutants(pl, m):
    """Cada error a propósito tiene que dar al menos un fallo que no estaba."""
    from mech3d import balsa_fold as bf
    R0 = json.loads(json.dumps(bf.fold(pl, m)))
    base = set(check(copy.deepcopy(R0), pl)[0])
    cp = lambda R, i: next(c for p in R["parts"] for c in p["copies"] if c["id"] == i)
    st = lambda R, k: next(s for s in R["steps"] if s["key"] == k)

    def move(R, i, k, d):
        cp(R, i)["M"][k] += d

    def flip(R, i):
        cp(R, i)["dir"] = [-v for v in cp(R, i)["dir"]]

    def lose(R, i):
        for s in R["steps"]:
            s["copies"] = [c for c in s["copies"] if c != i]

    def swap(R):
        a, b = st(R, "ribs"), st(R, "root")
        i, j = R["steps"].index(a), R["steps"].index(b)
        R["steps"][i], R["steps"][j] = b, a

    def late(R):
        p = next(p for p in R["parts"] if p["id"] == "web")
        c = p["copies"][0]
        lose(R, c["id"])
        c["step"] = st(R, "root")["n"]
        st(R, "root")["copies"].append(c["id"])

    def unglue(R, i):
        R["joints"] = [j for j in R["joints"] if i not in (j["a"]["copy"], j["b"]["copy"])]

    def shift(R):
        for q in R["joints"][5]["a"]["pts"]:
            q[1] += 3

    def grow(R):
        q = next(p for p in R["parts"] if p["id"] == "rib_3")["facets"][0]["outline"]
        k = max(range(len(q)), key=lambda i: q[i][0])
        q[k][0] += 1.0

    def side(R):
        cp(R, "side_L")["dir"] = [0.0, 1.0, 0.0]
    L = [("costilla corrida 0,5 mm", lambda R: move(R, "rib_3_R", 3, 0.5)), ("alma corrida 0,3 mm", lambda R: move(R, "web_R", 11, 0.3)), ("costilla que entra por debajo", lambda R: flip(R, "rib_4_R")),
         ("lateral que entra por dentro", side), ("copia perdida", lambda R: lose(R, "rib_5_L")), ("pasos cambiados", swap), ("costillita del alerón que entra por debajo", lambda R: flip(R, "ail_rib_2_R")), ("costillita del alerón corrida 0,5 mm", lambda R: move(R, "ail_rib_2_R", 3, 0.5)),
         ("chapa del alerón puesta antes de tiempo", lambda R: next(e for e in R["extras"] if e["id"] == "x_ail_top_R").update(step=st(R, "ail")["n"])), ("el alma después de las costillas", late),
         ("costilla sin uniones", lambda R: unglue(R, "rib_6_R")), ("marca de pegamento corrida", shift), ("cuaderna que entra por fuera", lambda R: flip(R, "former_2")),
         ("cara estirada", grow), ("refuerzo que entra por el otro lado del alma", lambda R: flip(R, "web_pack_1_R")), ("estabilizador que entra por debajo", lambda R: cp(R, "htail").update(dir=[0, 0, -1.0])),
         ("varillas antes de tiempo", lambda R: next(e for e in R["extras"] if e["id"] == "x_rod_1").update(step=1))]
    missed = 0
    for what, f in L:
        R = copy.deepcopy(R0)
        f(R)
        new = [b for b in check(R, pl)[0] if b not in base]
        missed += not new
        print(("visto   " if new else "NO VISTO"), what, "→", new[0][:110] if new else "")
    return missed


def ui(url):
    """Armado en la página: todos los pasos, en tres pantallas; al salir todo queda como estaba y el de foamboard sigue igual."""
    sys.path.insert(0, HERE)
    from ui_cdp import Page
    raw = json.load(open(os.path.join(HERE, "designs", (sys.argv[3] if len(sys.argv) > 3 else "trainer") + ".json"), encoding="utf-8"))["designs"]["def"]
    F, bad = "window.plane.fold.", []
    ok = lambda c, t: (bad.append(t), print("  ✗", t)) if not c else None
    p = Page(url, 390, 844, mobile=True, ui="simple")
    try:
        shut = "document.querySelectorAll('dialog[open]').forEach((d) => d.close());"
        p.js(f"window.plane.load({json.dumps(dict(raw, build={'method': 'balsa'}))}); return 1")
        time.sleep(1)
        for w, h in ((390, 844), (360, 640), (844, 390), (1280, 800)):
            p.size(w, h, mobile=w < 900)
            t = time.time()
            p.js(f"{shut} {F}open(); return 1")
            ok(p.wait(f"{F}state().steps > 0 && !{F}state().loading", 60), f"{w}×{h}: no abre: {p.js(f'return {F}state().error')}")
            s0 = p.js(f"return {F}state()")
            ok(s0["mode"] == "step" and s0["step"] == 1, f"{w}×{h}: no empieza en el paso 1")
            print(f"{w}×{h}: {s0['steps']} pasos, {s0['copies']} copias, abre en {time.time() - t:.1f} s (dibujar {s0['buildMs']} ms)")
            for n in range(1, s0["steps"] + 1):
                p.js(f"{shut} {F}step({n}); return 1")
                q = p.js("""await new Promise((r) => setTimeout(r, 60)); const R = (e) => e && e.getBoundingClientRect(), W = innerWidth, H = innerHeight, out = [];
                    const seen = (e) => { const b = R(e); return b.width > 0 && b.left >= -1 && b.right <= W + 1 && b.top >= -1 && b.bottom <= H + 1; };
                    for (const e of document.querySelectorAll('#foldlab button, #foldlab select')) { if (!e.offsetParent || e.closest('.fd-help,.fd-parts,.fd-menu')) continue; const b = R(e); if (b.width < 39.5 || b.height < 39.5) out.push('chico: ' + e.innerText + ' ' + b.width.toFixed() + '×' + b.height.toFixed()); if (!e.closest('.fd-js') && !seen(e)) out.push('fuera: ' + (e.dataset.f || e.id)); }
                    const nx = document.querySelector('.fd-nav[data-f=next]'), b = R(nx), top = document.elementFromPoint(b.left + b.width / 2, b.top + b.height / 2); if (!(top && nx.contains(top))) out.push('«Siguiente» tapado por ' + (top && (top.id || top.className)));
                    for (const s of ['#fd-blocks', '.fd-seg', '[data-f=guide]']) { const e = document.querySelector('#foldlab ' + s); if (e && e.offsetParent) out.push('se ve ' + s); }
                    for (const e of document.querySelectorAll('.fd-j span')) if (e.scrollWidth > e.clientWidth + 1 || R(e).right > R(e.parentNode).right) out.push('unión desbordada: ' + e.innerText);
                    const tx = document.querySelector('.fd-tx'); if (tx.scrollWidth > tx.clientWidth + 1) out.push('texto ancho'); const f = window.plane.fold.bounds();
                    return { out, vis: window.plane.fold.state().visible, free: f.free, k: [tx.scrollHeight, tx.clientHeight] };""")
                for t in q["out"]:
                    ok(False, f"{w}×{h} paso {n}: {t}")
                ok(q["vis"] > 0, f"{w}×{h} paso {n}: no se ve ninguna pieza")
                ok(q["free"][3] - q["free"][1] > (90 if h > 500 else 40), f"{w}×{h} paso {n}: el avión tiene {q['free'][3] - q['free'][1]:.0f} px de alto")
            if w == 390:
                a = p.js(f"{F}step(1); return 1") and p.js(f"return {F}state().step")
                p.click(".fd-nav[data-f=next]")
                ok(p.js(f"return {F}state().step") == a + 1, "«Siguiente» no pasa de paso")
                p.js(f"{F}separate(1); return 1")
                p.js(f"{F}separate(0); return 1")
                j = p.js(f"return {F}data().joints.find((j) => j.step === 3).id")
                p.js(f"{F}joint('{j}'); return 1")
                ok(p.js(f"return {F}state().step") == 3, "tocar una unión no lleva a su paso")
            p.js(f"{F}close(); return 1")
            ok(not p.js("return document.body.classList.contains('fold-on')"), "no cierra")
        T = p.js(f"return {F}data() ? 1 : 0")
        ok(T, "sin datos")
        p.js("window.plane.method('foamboard'); return 1")
        p.settle(900)
        p.js(f"{shut} {F}open(); return 1")
        ok(p.wait(f"{F}state().steps > 0 && !{F}state().loading", 90), f"foamboard ya no abre: {p.js(f'return {F}state().error')}")
        time.sleep(1.5)                                          # (si el avión se acaba de ajustar, el taller vuelve a pedir los datos)
        p.wait(f"{F}state().steps > 0 && !{F}state().loading", 60)
        q = p.js(f"return {{ m: {F}state().mode, b: !!document.querySelector('#fd-blocks').offsetParent, s: !!document.querySelector('.fd-seg').offsetParent, t: {F}test().ok, p: {F}parts().length }}")
        ok(q == {"m": "master", "b": True, "s": True, "t": True, "p": q["p"]} and q["p"] > 2, f"foamboard cambió: {q}")
        ok(not p.errors, f"consola: {p.errors[:4]}")
    finally:
        p.close()
    return len(bad)


if __name__ == "__main__":
    A = sys.argv[1:]
    if A[:1] == ["ui"]:
        n = ui(A[1] if len(A) > 1 else "http://localhost:8173/avion")
        print("TODO BIEN" if not n else f"{n} FALLOS")
        sys.exit(bool(n))
    fails = 0
    if "muestra" in A or "mutants" in A and "muestra" in A:
        import hacer_muestra as H
        got = [("muestra", H.pl, H.MODEL, None)]
    elif "mutants" in A:
        got = [("trainer", *case("trainer", "def", "mm"))]
    else:
        U = [u for u in ("mm", "in") if u in A] or ["mm", "in"]
        L = [(t, s, u) for u in U for t, s in CASES if not [a for a in A if re.fullmatch(r"[a-z_]+(:\w+)?", a) and a not in ("mm", "in", "texts")] or t in A or f"{t}:{s}" in A]
        k = next((a for a in A if re.fullmatch(r"\d+/\d+", a)), "1/1").split("/")
        L = L[int(k[0]) - 1::int(k[1])]
        got = ((f"{t}:{s} {u}", *case(t, s, u)) for t, s, u in L)
    texts = set()
    for tag, pl, m, raw in got:
        if m is None:
            print("MAL ", tag, "no sale:", pl["support"])
            fails += 1
            continue
        if "mutants" in A:
            fails += mutants(pl, m)
            continue
        R, bad = run(tag, pl, m, raw)
        fails += len(bad)
        S = re.compile(r"(?<=[.!?])\s+(?=[A-ZÁÉÍÓÚÑ¿¡])")
        texts |= {q for s in R["steps"] for q in [s["title"], *S.split(s["text"]), *S.split(s["wait"])] if q} | {j["what"] for j in R["joints"]} | {q for n in R["notes"] for q in S.split(n)}
    if "texts" in A:
        fn = next((a for a in A if a.endswith(".txt")), None)
        norm = sorted({re.sub(r"\d+(,\d+)?( a \d+| y \d+|, \d+)*", "{}", t).rstrip(".") for t in texts})
        print("\n".join(norm), file=open(fn, "w", encoding="utf-8") if fn else sys.stdout)
    print("TODO BIEN" if not fails else f"{fails} FALLOS")
    sys.exit(bool(fails))
