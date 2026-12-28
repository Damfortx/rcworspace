"""BALSA: el avión como un juego de piezas que se eligen por separado (docs/avion/specs/balsa_todos.md §3).

Un avión = una o varias ALAS + un CUERPO + MOTOR + TREN + COLA + lo que UNE unas alas con otras + los MANDOS. Cada hueco lo llena una «familia»: una manera de
hacerlo en madera, con sus condiciones (tablas data/balsa*.json, que lee también la página) y su módulo (`size` o `check`, `build`…). No hay código por tipo de avión.
    traits(d, SS, F)    lo que hay que saber del diseño para elegir (los «rasgos»; app/static/plane/balsafam.js saca los mismos)
    plan(d, SS, F)      (Kit o None, códigos de lo que falta)
    Kit.size(b, acro)   las cuentas de resistencia de todo; si una familia no aguanta, prueba la siguiente
    Kit.build(b, ctx)   (Model, planchas, pesos), igual que balsa.build
Para añadir una manera de construir: una entrada en la tabla de su encargo y un módulo. Aquí no se toca nada.
"""
import importlib
import itertools
import json
import os
import re

import numpy as np

from mech3d import aircraft as ac, balsa_geo as geo, balsa_wing as bw

R = geo.RULES
KINDS = ("wing", "body", "power", "gear", "tail", "link", "control")
WINGS = ("wing", "wing2", "wing3")
PRE = {"wing": "", "wing2": "w2_", "wing3": "w3_"}              # delante del id de todo lo de esa ala
TAG = {"upper": " · ala de arriba", "lower": " · ala de abajo", "middle": " · ala de en medio", "canard": " · alita de delante", "tandem": " · ala de atrás", "main": ""}
CODE = {"fw": "family", "role": "wings", "wings": "wings", "shape": "shape", "band": "shape", "breaks": "breaks", "dih": "dihedral", "dih0": "dihedral", "theta": "sweep", "seat": "height",
        "inc": "tilt", "tail": "tail", "fins": "tail", "engine": "engine", "engine_on": "engine", "motors": "engine", "body": "body", "booms": "body", "twin": "twin", "gear": "gear", "air": "stack"}
AIR = 20.0                                                      # mm entre el techo y el ala: con más, no apoya en el cuerpo


def _load():
    """Las familias de siempre (balsa.json) y las de cada encargo (balsa_alas.json, balsa_cuerpos.json, balsa_colas.json), en ese orden: manda la primera que vale."""
    base = os.path.join(ac.ROOT, "app", "static", "plane", "data")
    out = [dict(q) for q in geo.DATA["familias"]]
    for n in ("alas", "cuerpos", "colas"):
        with open(os.path.join(base, f"balsa_{n}.json"), encoding="utf-8") as f:
            t = json.load(f)
        out += [dict(q) for q in t["familias"]]
        geo.DATA["msgs"].update(t.get("msgs") or {})
        geo.DATA["size_codes"] += [c for c in t.get("size_codes") or [] if c not in geo.DATA["size_codes"]]
    return out


FAMS = _load()
OWN = {c for c in geo.DATA["size_codes"] if c in geo.DATA["msgs"]} - {"cabane"}      # motivos de tamaño que la familia explica con sus palabras (msgs de su tabla)


def span_of(d, every=False):
    """Envergaduras (mm) que admiten las familias de las alas de este diseño, para buscar el tamaño que sí sale; None si es de los de siempre. every: también en ésos, contando todas las que valen."""
    SS, F = ac.surfaces(d), ac.make_fus(d)
    if every:
        L = [f["span"] for f in options("wing", traits(d, SS, F)["alas"][0]) if f.get("span")]
        return (min(q[0] for q in L), max(q[1] for q in L)) if L else None
    k = plan(d, SS, F)[0]
    if k is None or k.classic:
        return None
    L = [c.f["span"] for c in k.wings if c.key == "wing" and c.f.get("span")]
    return (max(q[0] for q in L), min(q[1] for q in L)) if L else None


# ------------------------------------------------------------------------------------------------------------ rasgos
def wing_traits(d, SS, F, key):
    """Lo que hay que saber de un ala. `seat`: alta | baja | media (atraviesa el cuerpo) | aire (por encima, sin tocarlo) | sin (no hay cuerpo)."""
    w, S, P = d[key], SS[key], bw.Panel(SS[key], 1.0)
    D = [float(n[3]) for n in S.nodes[:-1]] if S.multi else [float(w.get("dihedral") or 0.0)]
    seat, air = "sin", 0.0
    if F is not None:
        q = bw.seat(S, F)
        air = min(float(S.wpoint(1e-6, f, -1)[2]) for f in np.linspace(0.05, 0.95, 15)) - q["top"]
        seat = "aire" if air > AIR else "media" if q["g"] > R["gap_max"] else q["mode"]
    return {"key": key, "role": "main" if key == "wing" else w.get("role") or {"wing2": "upper", "wing3": "middle"}[key], "shape": w.get("shape") or "trap", "breaks": len(S.breaks),
            "dih": max(D, key=abs), "dih0": D[0], "theta": abs(float(P.theta)), "band": bool(bw.spar_band(P)), "seat": seat, "air": air, "inc": abs(float(S.incidence)),
            "span": float(w["span"]), "chord": float(S.cr)}


def traits(d, SS, F):
    """Rasgos del avión entero; `alas` = los de cada ala."""
    fw = d.get("type") == "flying_wing"
    E, T, f = d.get("engines") or {}, d.get("tail") or {}, d["fuselage"]
    keys = [k for k in WINGS if k == "wing" or (d.get(k) or {}).get("on") and k in SS]
    motor = {"pusher": "pusher", "tractor": "nose", "nose": "nose"}.get((d.get("motor") or {}).get("mount"), "none") if fw else E.get("layout") or "nose"
    tail = "none" if fw else T.get("type") or "conventional"
    if not fw and tail in ("conventional", "t", "cruciform") and not (d["htail"]["on"] and d["vtail"]["on"]):
        tail = "parte"                                          # (alguien apagó el estabilizador o la deriva)
    o = {"fw": fw, "wings": len(keys), "tail": tail, "fins": 2 if fw or int(T.get("fins") or 1) > 1 else 1, "engine": motor, "engine_on": E.get("on") or "" if motor == "pylon" else "",
         "motors": len(E.get("y") or []), "body": "none" if fw or F is None else f.get("kind") or "classic", "booms": bool((f.get("booms") or {}).get("on")), "twin": bool((f.get("twin") or {}).get("on")),
         "gear": (d.get("gear") or {}).get("kind") or "none"}
    o["alas"] = [dict(o, **wing_traits(d, SS, F, k)) for k in keys]
    return o


def misses(cond, t):
    """Condiciones de la tabla que no se cumplen: [min, max] de números = entre los dos; lista = uno de ésos; {"no": lista} = ninguno de ésos; suelto = igual."""
    out = []
    for k, v in cond.items():
        q = t[k]
        if isinstance(v, list) and len(v) == 2 and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in v):
            ok = v[0] - 1e-9 <= q <= v[1] + 1e-9
        else:
            ok = q not in v["no"] if isinstance(v, dict) else q in v if isinstance(v, list) else q == v
        if not ok:
            out.append(k)
    return out


# ------------------------------------------------------------------------------------------------------------ componentes
class Comp:
    """Un hueco del avión ya elegido: la familia `f` (su fila de la tabla), lo que dieron sus cuentas (`z`) y lo que publicó al hacerse (`info`)."""

    def __init__(self, kind, key, f, t, pre="", tag=""):
        self.kind, self.key, self.f, self.t, self.pre, self.tag = kind, key, f, t, pre, tag
        self.id, self.z, self.info, self.share = f["id"], {}, {}, 1.0

    def fn(self, name):
        """La función de su módulo («fn» de la tabla = prefijo, si un módulo hace varias familias), o None."""
        if not self.f.get("mod"):
            return None
        m = importlib.import_module("mech3d." + self.f["mod"])
        return getattr(m, f"{self.f['fn']}_{name}" if self.f.get("fn") else name, None)


def options(kind, t):
    return [f for f in FAMS if f["de"] == kind and f.get("on", True) and not misses(f["if"], t)]


def _codes(kind, t):
    """Por qué no hay ninguna: lo que le falta a la que menos falla."""
    L = [misses(f["if"], t) for f in FAMS if f["de"] == kind and f.get("on", True) and "fw" not in misses({k: v for k, v in f["if"].items() if k == "fw"}, t)]      # (a un avión con cuerpo no se le habla de alas volantes)
    out = []
    for k in min(L, key=lambda q: (len(q), "body" in q)) if L else []:      # (entre dos que fallan en una cosa, la que sí vale para ese cuerpo)
        c = CODE.get(k, kind)
        out += [c] if c not in out else []
    return out or [{"wing": "shape", "link": "wings", "control": "tail"}.get(kind, kind)]


def high_low(t):
    """Un ala en alto sobre su cabaña y otra apoyada en el techo del cuerpo: los pies de la cabaña caen encima de ésa."""
    return any(w["seat"] == "aire" for w in t["alas"]) and any(w["seat"] == "alta" and w["role"] in ("main", "lower") for w in t["alas"])


def plan(d, SS, F, skip=0):
    """(Kit, []) con la primera combinación que encaja entre sí, o (None, códigos)."""
    t = traits(d, SS, F)
    need, why = [], []
    for w in t["alas"]:
        need.append(("wing", w["key"], options("wing", w), w))
    for k in KINDS[1:]:
        need.append((k, k, options(k, t), t))
    for kind, key, L, q in need:
        if not L and kind != "control":
            why += [c for c in _codes(kind, q) if c not in why]
    if high_low(t) and "bajo" not in why:
        why.append("bajo")
    if why:
        return None, why
    good = []
    for pick in itertools.islice(itertools.product(*[L or [None] for _, _, L, _ in need]), 4000):
        have = {}
        for f in pick:
            if f:
                have.setdefault(f["de"], []).extend(f.get("da") or [])
        if all(set(v) & set(have.get(k, [])) for f in pick if f for k, v in (f.get("pide") or {}).items()):
            good.append(pick)
            if len(good) > skip:
                break
    if len(good) <= skip:
        return None, ["mezcla"]
    out = [Comp(kind, key, f, q, PRE.get(key, "") if kind == "wing" else "", TAG[q["role"]] if kind == "wing" else "") for (kind, key, _, q), f in zip(need, good[skip]) if f]
    return Kit(d, SS, F, t, out), []


# ------------------------------------------------------------------------------------------------------------ nombres de las otras alas
def rename(res, pre, tag):
    """Lo de un ala que no es la principal, con su propio id y su nombre. Se hace nada más construirla, antes de numerar."""
    parts, sticks, joints, info = res
    ids = {p.id for p in [*parts, *sticks]}
    jid = lambda s: "+".join(pre + q if q.split(".")[0] in ids else q for q in s.split("+"))
    for p in [*parts, *sticks]:
        p.id, p.pre, p.name = pre + p.id, pre, p.name + tag
        if hasattr(p, "name_mirror"):
            p.name_mirror += tag
        for f in getattr(p, "feats", ()):
            f.joint, f.mate = jid(f.joint) if f.joint else f.joint, pre + f.mate if f.mate in ids else f.mate
    for j in joints:
        j["id"] = jid(j["id"])
        for k in "ab":
            j[k] = dict(j[k], part=pre + j[k]["part"] if j[k]["part"] in ids else j[k]["part"])
    return parts, sticks, joints, info


def elevones(t):
    """¿Lo mandan todo los mandos del ala (ala volante, delta)? Entonces no son alerones: son elevones."""
    return t["tail"] == "none" and t["wings"] == 1


def mando(s, to):
    """«alerón» dicho con el nombre del mando que es de verdad: to = "elevón" | "elevador"."""
    many = {"elevón": "elevones", "elevador": "elevadores"}[to]
    for a, b in (("alerones", many), ("alerón", to)):
        s = s.replace(a, b).replace(a.capitalize(), b.capitalize())
    return s


# ------------------------------------------------------------------------------------------------------------ el avión
class Kit:
    def __init__(self, d, SS, F, t, comps):
        self.d, self.SS, self.F, self.t, self.comps = d, SS, F, t, comps
        self.wings = [c for c in comps if c.kind == "wing"]
        A = {c.key: _area(SS[c.key]) for c in self.wings}
        for c in self.wings:                                    # con varias alas, a cada una se le cuenta un 10 % más de lo que le toca por superficie (balsa_bi.share)
            c.share = min(1.0, 1.10 * A[c.key] / sum(A.values())) if len(A) > 1 else 1.0

    def one(self, kind):
        """El componente de ese hueco (no «wing»: para eso está `wing(key)`)."""
        return next((c for c in self.comps if c.kind == kind), None)

    def wing(self, key="wing"):
        return next((c for c in self.wings if c.key == key), None)

    @property
    def classic(self):
        """¿Es de los de siempre: un ala, caja y cola de chapa, todo con los módulos de siempre?"""
        return len(self.wings) == 1 and self.t["body"] not in R["bodies_no"] and all(c.f.get("clasica") for c in self.comps)

    @property
    def front(self):
        """Dónde está el cortafuegos: "nose" (delante, como siempre), "rear" (detrás del cuerpo, un motor que empuja) o "" (el cuerpo no lleva motor)."""
        return {"nose": "nose", "pusher": "rear"}.get(self.t["engine"], "")

    def view(self, c):
        """El diseño y las superficies vistos como si sólo tuviera el ala `c`, con su parte del peso: así valen las funciones de siempre."""
        if c.key == "wing" and len(self.wings) == 1:
            return self.d, self.SS
        d = dict(self.d, wing=self.d[c.key], mass=dict(self.d["mass"], target_g=self.d["mass"]["target_g"] * c.share))
        for k in ("wing2", "wing3"):
            if d.get(k):
                d[k] = dict(d[k], on=False)
        return d, dict(self.SS, wing=self.SS[c.key])

    # --- cuentas
    def size(self, b, acro=False):
        """Las cuentas de todo. Devuelve las del ala principal (lo que espera balsa._check), con `kit` y con `bad` de lo primero que no aguanta en ningún hueco."""
        bad = None
        for c in self.comps:
            fn = c.fn("size" if c.kind == "wing" else "check")   # (en las colas `size` ya era otra cosa)
            if fn is None:
                continue
            if c.kind == "wing":
                d, S = self.view(c)
                more = {"kit": self, "comp": c} if "kit" in fn.__code__.co_varnames[:fn.__code__.co_argcount + fn.__code__.co_kwonlyargcount] else {}
                if not self.classic and "firm" in fn.__code__.co_varnames[:fn.__code__.co_argcount]:
                    more["firm"] = True
                c.z = fn(d, S["wing"], self.F, b, acro, **more)
                lim = c.f.get("span")
                if lim and not lim[0] <= d["wing"]["span"] <= lim[1]:
                    c.z = dict(c.z or {}, bad=("span", d["wing"]["span"]))
            else:
                c.z = fn(self, c, b, acro)
            bad = bad or c.z.get("bad")
        z = dict(self.wings[0].z, kit=self, bad=bad)
        z.setdefault("left", R["side_min"])
        if bad is None and not self.classic and self.wings[0].f.get("if") and "asiento" in (self.wings[0].f.get("da") or []) and z["left"] < R["side_min"]:
            z["bad"] = ("side", round(z["left"], 1))             # (junto al asiento quedaría un lateral demasiado bajo: ni batería ni servos)
        return z

    # --- piezas
    def call(self, c, name, *a, **k):
        fn = c.fn(name) if c else None
        return fn(*a, **k) if fn else None

    def ctx(self, c, ctx, **k):
        return dict(ctx, kit=self, comp=c, size=c.z if c.kind == "wing" else ctx["size"], **k)

    def rest(self, m, b, ctx):
        """Todo lo que no son alas, en su orden, sumado a `m`. Se repite entero para cada morro que se prueba (balsa_mass.nose). Devuelve la info del cuerpo."""
        d, SS, F = self.d, self.SS, self.F
        q = self.one("body")
        bi = q.info = m.add("body", q.fn("build")(d, b, SS, F, self.wings[0].info, self.ctx(q, ctx)))
        for k in ("power", "gear", "link", "tail", "control"):
            c = self.one(k)
            if c is not None and c.fn("build"):
                c.info = m.add(k, c.fn("build")(d, b, SS, F, bi, self.ctx(c, ctx, piezas=m.parts)))
        return bi

    def build(self, b, ctx):
        """Las piezas del avión entero, numeradas y ya partidas, y sus planchas: (Model, planchas, pesos)."""
        from mech3d import balsa_mass, balsa_sheets
        m = geo.Model(warns=ctx["warns"])
        m.info["wings"] = [{"key": c.key, "pre": c.pre, "tag": c.tag} for c in self.wings]
        ask = {}
        for c in self.comps:                                    # costillas que piden los demás (góndolas, vigas, montantes…): {ala: [estación Y…]}
            for k, v in (self.call(c, "stations", self, c, b) or {}).items():
                ask.setdefault(k, []).extend(v)
        for c in self.wings:
            d, S = self.view(c)
            k = {"stations": tuple(ask[c.key])} if ask.get(c.key) else {}
            res = c.fn("build")(d, b, S, self.F, self.ctx(c, ctx, **k))
            c.info = m.add(c.key, rename(res, c.pre, c.tag) if c.pre else res)
        if elevones(self.t):
            for p in [*m.parts, *m.sticks]:
                for k in ("name", "name_mirror", "where", "how"):
                    if getattr(p, k, None):
                        setattr(p, k, mando(getattr(p, k), "elevón"))
        if not self.classic:
            m.info["kit"] = self
        n0 = self.one("body").f.get("morro")
        ctx["X0"] = balsa_mass.nose(self.d, self.SS, self.F, self.wings[0].info, ctx, m, lambda q, c: self.rest(q, b, c)) if n0 else 0.0
        self.rest(m, b, ctx)
        for c in self.comps:                                    # la última palabra: agujeros en piezas de otro (cables, tornillos) y avisos
            self.call(c, "finish", self, c, m, b, ctx)
        for p in m.parts if not self.classic else ():           # una raya marcada justo encima de un corte: ese trozo sobra (y el archivo sin kerf lo daría por repetido)
            p.marks = geo.clear_marks(p)
        if not self.classic:
            n = sum(2 for c in self.wings if c.key == "wing" or c.t["role"] not in ("canard", "tandem") for q in [self.d[c.key]] if (q.get("ailerons") or {}).get("on") or (q.get("elevons") or {}).get("on"))
            if n:
                ctx["buy"].append({"kind": "hardware", "mat": None, "t": None, "size": None, "qty": n, "text": f"{n} cuernos con su varilla de 2 mm para los " + ("elevones" if elevones(self.t) else "alerones")})
            if any(c.t["role"] == "tandem" for c in self.wings):
                ctx["buy"].append({"kind": "hardware", "mat": None, "t": None, "size": None, "qty": 2, "text": "2 cuernos con su varilla de 2 mm para el elevador del ala de atrás"})
            T = [x.get("text") or "" for x in ctx["buy"]]
            if any("de mando para la cola" in x and "varillas" not in x for x in T):      # (la cola ya pide sus cuernos y su alambre por separado)
                ctx["buy"][:] = [x for x in ctx["buy"] if not (x.get("text") or "").endswith("cuernos y varillas de mando para la cola")]
            if self.t["gear"] in ("skid", "floats", "hull"):       # (sin ruedas no hay alambre de tren; los flotadores piden el suyo)
                ctx["buy"][:] = [x for x in ctx["buy"] if " para el tren, con abrazaderas" not in (x.get("text") or "")]
        for q in (ctx["buy"],) if not self.classic else ():     # la cinta y la fibra las piden todas las alas
            seen = set()
            q[:] = [x for x in q if not (x.get("text") in seen or seen.add(x.get("text")))]
        if not self.classic:                                    # antes de pesar: los tapajuntas de lo que se parte (en un delta grande, casi 40 g) también cuentan
            self.fit(m, b, ctx)
        mass = balsa_mass.sum_up(m, self.d, self.SS, self.F, ctx)
        if self.classic:
            self.fit(m, b, ctx)
        for i, p in enumerate(m.parts, start=1):                # número = orden de armado
            p.num = i
        self.parts = m.parts
        return m, balsa_sheets.layout(m, b, ctx), mass

    def fit(self, m, b, ctx):
        """balsa_sheets.fit_parts, por separado para cada ala: el alma se parte lejos de su propio servo y de sus varillas, no de las de otra."""
        from mech3d import balsa_sheets
        if len(self.wings) == 1:
            return balsa_sheets.fit_parts(m, b, ctx)
        b = balsa_sheets.board_turn(m, b)
        own, where = {id(p) for p in m.parts}, {}
        for c in self.wings:
            mine = [p for p in m.parts if p.pre == c.pre] if c.pre else [p for p in m.parts if not p.pre]
            q = geo.Model(mine, m.sticks, [], dict(m.info, wing=c.info), m.warns)
            balsa_sheets.fit_parts(q, b, dict(ctx, size=c.z))
            m.joints += q.joints
            last = None
            for p in q.parts:                                   # los tapajuntas nuevos, justo detrás de la pieza que unen
                if id(p) in own:
                    last = p
                    continue
                p.pre = c.pre
                p.name = p.name_mirror = p.name.replace(c.tag, "") + c.tag if c.tag else p.name
                where.setdefault(id(last), []).append(p)
        m.parts = [k for p in m.parts for k in (p, *where.get(id(p), ()))]

    # --- textos del resumen
    def steps(self, S):
        """Los pasos cortos de balsa._steps, retocados por cada componente (función `resumen(kit, comp, pasos)`) y con los pasos propios de los que no la tienen, en su sitio."""
        for c in self.comps:
            S = self.call(c, "resumen", self, c, S) or S
        if self.classic:
            return S
        if not self.one("body").info.get("trays"):               # sin caja: ni listones, ni techo, ni tapa
            S = [s for s in S if not s.startswith(("Pega los listones de las esquinas", "Pega el piso y el techo"))]
        if self.t["fw"]:                                         # un cajón sin bandeja ni cola
            S = [s.replace("Cuerpo: encaja la bandeja de la batería en las cuadernas en forma de U, por su lado abierto. Mételo todo en un lateral, sobre la mesa, y pon el otro, sin pegamento.",
                           "Cuerpo: mete las cuadernas en un lateral, sobre la mesa, y pon el otro, sin pegamento.").replace("Pega los listones de las esquinas y, con epoxi, ", "Pega con epoxi ") for s in S if not s.startswith("Cola: el estabilizador")]
            S = [s + " Antes, pega por dentro de cada tapa de la punta las dos tuercas de su deriva." if s.startswith("Lija las dos mitades") else s for s in S]
        if elevones(self.t):
            S = ["Elevones: pega las chapas y el listón de delante; ponlos con cinta de tela." if s.startswith("Alerones: ") and not any(bare(p).startswith("ail_rib") for p in self.parts) else mando(s, "elevón") for s in S]
        own = [dict(q, tail=c.kind == "tail") for c in self.comps if not c.fn("resumen") for q in c.info.get("pasos") or []]
        if any(q["tail"] and q["key"] in ("cola_stab", "cola_v", "cola_pie", "cola_derivas") for q in own):
            S = [s for s in S if not s.startswith("Cola: el estabilizador")]
        if self.front != "nose":
            S = [s.replace("Pega los listones de las esquinas y el cortafuegos (con epoxi).", "Pega los listones de las esquinas y, con epoxi, la cuaderna de delante" + (" y el cortafuegos, que va detrás." if self.front else ".")) for s in S]
        if self.front == "":
            S = [s.replace("Pon los servos, el motor y la batería.", "Pon los servos y la batería.") for s in S]
        after = {}
        for q in own:                                            # detrás de qué paso de los de siempre va cada uno (un paso puede ir detrás de otro nuevo)
            k, seen = q["after"], 0
            while seen < 20 and any(r["key"] == k for r in own):
                k, seen = next(r["after"] for r in own if r["key"] == k), seen + 1
            after.setdefault(SHORT.get(k.rsplit(":", 1)[-1], "Forra "), []).append(q)
        out = []
        for s in S:
            out.append(s)
            for k in [k for k in after if s.startswith(k)]:
                out += [f"{q['title']}. {' '.join(q['text'])}" for q in after.pop(k)]
        if self.t["gear"] in ("tricycle", "taildragger"):
            out = [s + " Sujeta el alambre del tren a su placa con las abrazaderas y pon las ruedas." if s.startswith("Pon los servos") else s for s in out]
        out = [q for s in out for q in (["Con el motor desconectado, comprueba en la emisora que cada mando va hacia su lado. Los detalles están en el armado paso a paso, en la página."] if s.startswith("Equilibra") else []) + [s]]
        i = next((i for i, s in enumerate(out) if s.startswith("Forra ")), len(out))      # (los que iban detrás de un paso que este avión no tiene)
        out[i:i] = [f"{q['title']}. {' '.join(q['text'])}" for k in list(after) for q in after[k]]
        return out


# con qué empieza el paso corto donde va cada paso del armado
SHORT = {"start": "Separa las piezas", "web": "Semiala derecha", "ribs": "Semiala derecha", "root": "Semiala derecha", "rear": "Pega la tapa de arriba", "top": "Pega las chapas de arriba", "flip": "Dale la vuelta", "bot": "Dale la vuelta",
         "left": "Semiala izquierda", "join": "Une las dos", "centre": "Cierra el centro", "tips": "Cierra el centro", "ail": "Alerones", "ail_l": "Alerones", "ail2": "Alerones", "side1": "Cuerpo", "formers": "Cuerpo", "side2": "Cuerpo",
         "plates": "Pega los listones", "floor": "Pega el piso", "roof": "Pega el piso", "mount": "Pega el piso", "stab": "Cola", "fin": "Cola", "ctrl": "Cola", "film": "Forra ", "gear": "Pon los servos"}


def _area(S):
    N = S.nodes
    return sum((q[0] - p[0]) * (p[1] + q[1]) / 2 for p, q in zip(N[:-1], N[1:])) * (1 if S.vert else 2)


def bare(p):
    """El id de una pieza sin el prefijo de su ala: el que conocen las reglas del armado."""
    return p.id[len(p.pre):] if p.pre and p.id.startswith(p.pre) else p.id


def infos(m):
    """[(componente, info)] de un Model hecho por un Kit."""
    k = m.info.get("kit")
    return [(c, c.info) for c in k.comps] if k else []


def extra(m, key):
    """Lo que publican los componentes en `info[key]` (listas: «pasos», «figs», «equipo», «lamina», «mandos», «servos»), todo junto."""
    return [q for _, i in infos(m) for q in (i or {}).get(key) or []]


def pick(m, pats):
    """Piezas y listones cuyo id casa con alguno de los patrones."""
    return [p for p in [*m.parts, *m.sticks] if any(re.search(r, p.id) for r in pats)]
