"""BALSA: armado paso a paso de un biplano. Mismo contrato que `balsa_fold` (docs/avion/specs/balsa_spec.md §7).

No repite cuentas: arma por separado el avión con el ala de abajo y el ala de arriba con `balsa_fold.fold` (cada una con sus nombres de siempre) y los junta:
ala de abajo → ala de arriba → cuerpo → cabaña → se prueba el ala de abajo → cola → el ala de arriba llega entera a su sitio, con los montantes.
"""
import copy

import numpy as np

from mech3d import balsa_bi as bi, balsa_fold as bf, balsa_geo as geo, foam_fold as ff

ALIAS = {"strut_lug": "tip_lug"}                                # para balsa_fold las orejas son «de la punta»: ahí se pegan, antes de lijar y forrar
BACK = {v: k for k, v in ALIAS.items()}
CAB = ("cabane", "cabane_front", "cabane_plate")
WING = [k for k, *_ in bf.STEPS[:[k for k, *_ in bf.STEPS].index("side1")]]      # todos los pasos del ala, alerones incluidos
ORDER = [("lo", k) for k in WING] + [("up", k) for k in WING] + [("lo", k) for k in ("side1", "formers", "side2", "plates", "floor", "roof")] + [("new", "cabane")] + \
        [("lo", k) for k in ("mount", "stab", "fin", "ctrl")] + [("new", "upper")] + [("lo", k) for k in ("film", "gear", "balance")]


def _sub(pl, m, up):
    """Un trozo del avión (el ala de arriba, o todo lo demás) con los nombres que conoce balsa_fold: (planos, Model)."""
    mine = lambda i: i.startswith(bi.UP) == up
    name = lambda i: (lambda q: ALIAS.get(q, q))(i[len(bi.UP):] if i.startswith(bi.UP) else i)
    jid = lambda s: "+".join(name(q.split(".", 1)[0]) + ("." + q.split(".", 1)[1] if "." in q else "") for q in s.split("+"))

    def part(p):
        q = copy.copy(p)
        q.id = name(p.id)
        q.name, q.name_mirror = (getattr(p, k, p.name).replace(bi.TAG, "") if up else getattr(p, k, p.name) for k in ("name", "name_mirror"))
        if hasattr(p, "feats"):
            q.feats = []
            for f in p.feats:
                g = copy.copy(f)
                g.mate, g.joint = name(f.mate), jid(f.joint) if f.joint else ""
                q.feats.append(g)
        return q
    J = [dict(j, id=jid(j["id"]), a=dict(j["a"], part=name(j["a"]["part"])), b=dict(j["b"], part=name(j["b"]["part"]))) for j in m.joints
         if mine(j["a"]["part"]) and mine(j["b"]["part"])]
    info = {"wing": m.info["wing2"]} if up else {k: v for k, v in m.info.items() if k not in ("wing2", "bi")}
    M = geo.Model([part(p) for p in m.parts if mine(p.id)], [part(s) for s in m.sticks if mine(s.id)], J, info, [])
    P = dict(pl, sheets=[dict(s, parts=[dict(q, id=name(q["id"])) for q in s["parts"] if mine(q["id"])]) for s in pl["sheets"]],
             model3d=[dict(e, part=name(e["part"]), id=e["id"].replace(e["part"], name(e["part"]), 1)) for e in pl["model3d"] if mine(e["part"])])
    return P, M


def _names(o, up):
    """Los nombres de verdad otra vez, en toda la respuesta."""
    def one(i):
        x = i.startswith("x_")
        i = i[2:] if x else i
        for a, b in BACK.items():
            if i.startswith(a):
                i = b + i[len(a):]
        return ("x_" if x else "") + (bi.UP if up else "") + i
    for p in o["parts"]:
        p["id"] = one(p["id"])
        if up:
            p["name"], p["name_mirror"] = p["name"] + bi.TAG, p["name_mirror"] + bi.TAG
        for c in p["copies"]:
            c["id"] = one(c["id"])
            if up:
                c["name"] += bi.TAG
    for j in o["joints"]:
        for k in "ab":
            j[k]["copy"] = one(j[k]["copy"])
        if "with" in j:
            j["with"] = one(j["with"])
        if up:
            j["id"] = "u" + j["id"]
    for e in o["extras"]:
        e["id"] = one(e["id"])
        if "with" in e:
            e["with"] = one(e["with"])
        if up and bi.TAG not in e["name"]:
            e["name"] += bi.TAG
    for s in o["steps"]:
        s["copies"], s["folds"] = [one(i) for i in s["copies"]], [one(i) for i in s["folds"]]
        s["joints"] = ["u" + i for i in s["joints"]] if up else s["joints"]
        for q in s.get("slides", []) + s.get("moves", []):
            q["copies"] = [one(i) for i in q["copies"]]
    return o


def fold(pl, m, raw=None):
    A, C = (_names(bf.fold(*_sub(pl, m, up), raw), up) for up in (False, True))
    geom = {c["id"]: np.array(c["M"], float).reshape(4, 4) for o in (A, C) for p in o["parts"] for c in p["copies"]}
    key = {}                                                    # de cada mitad: número de paso → clave
    for tag, o in (("lo", A), ("up", C)):
        key[tag] = {s["n"]: (tag, s["key"]) for s in o["steps"]}
    cut = lambda i: next((q for q in sorted((*CAB, "strut"), key=len, reverse=True) if i == q or i.startswith(q + "_") and i[len(q) + 1:][:1] in "RL" or i.startswith(q + ".")), None)
    lean = sum(m.info[w]["panel"].tan for w in ("wing", "wing2")) / 2       # el montante llega siguiendo el diedro de las alas
    new = lambda i: None if cut(i) is None else ("new", "upper") if cut(i) == "strut" else ("new", "cabane")
    # --- a qué paso va cada cosa
    for tag, o in (("lo", A), ("up", C)):
        K = key[tag]
        for p in o["parts"]:
            for k in ("trim", "until"):
                if k in p:
                    p[k] = K[p[k]]
            for c in p["copies"]:
                c["step"] = new(c["id"]) if tag == "lo" and new(c["id"]) else K[c["step"]]
                sg = -1.0 if c["side"] == "L" else 1.0
                q = cut(c["id"]) if tag == "lo" else None
                if "strut_lug" in c["id"]:                      # la oreja entra entre dos costillas por la cara del ala por donde asoma, no desde la punta
                    c["dir"] = [0.0, 0.0, 1.0 if tag == "lo" else -1.0]
                if q:
                    c["dir"] = [0.0, sg, round(lean, 4)] if q == "strut" else [0.0, sg, 0.0] if q == "cabane" else [0.0, 0.0, 1.0]
                    c["explode"] = {"cabane": [0.0, 70.0 * sg, 60.0], "strut": [0.0, 130.0 * sg, 60.0], "cabane_front": [-60.0, 0.0, 90.0], "cabane_plate": [30.0, 0.0, 90.0]}[q]
        for j in o["joints"]:
            q = [new(j[k]["copy"]) for k in "ab"] if tag == "lo" else [None, None]
            j["step"] = ("new", "upper") if ("new", "upper") in q else ("new", "cabane") if any(q) else K[j["step"]]
            if ("new", "upper") in q:
                j["what"], j["kind"] = "los montantes con las orejas de las alas", "encaje"
            elif any(q):
                ids = {cut(j[k]["copy"]) for k in "ab"}
                j["what"] = "el travesaño con las placas de la cabaña" if "cabane_front" in ids else "la placa de las tuercas con las placas de la cabaña" if "cabane_plate" in ids else "las placas de la cabaña con los laterales"
            elif any("strut_lug" in j[k]["copy"] for k in "ab"):
                j["what"] = "la oreja del montante con su costilla"
        for e in o["extras"]:
            e["step"] = K[e["step"]]
    joints = A["joints"] + C["joints"]
    # --- las uniones entre una mitad y la otra: las orejas de arriba y la lengüeta del ala
    src = {p.id: p for p in m.parts}

    def world(pid, side, f, w):
        p = src[pid]
        M = next(M for s, M in p.place if s == side)
        return geo.at(M, np.c_[f.pts, np.full(len(f.pts), w)])

    def loc(cid, P):
        M = geom[cid]
        return ff._r((np.asarray(P) - M[:3, 3]) @ M[:3, :3], 2)
    for j in m.joints:
        a, b = j["a"]["part"], j["b"]["part"]
        if a.startswith(bi.UP) == b.startswith(bi.UP):
            continue
        fa = src[a].get(j["a"]["feat"])
        area = j["kind"] == "face"
        for side in ("R", "L"):
            P = world(a, side, fa, src[a].tr if area else src[a].tr / 2)
            if not area:                                        # la lengüeta: su línea dentro de la ranura
                x = float(np.mean([M[0, 3] for _, M in src[b].place])) + src[b].tr / 2
                z = P[:, 2]
                P = np.array([(x, float(P[:, 1].mean()), z.min()), (x, float(P[:, 1].mean()), z.max())])
            Q = np.vstack([P, P[:1]]) if area else P
            ca, cb = a + "_" + side, b + ("_" + side if src[b].mirror else "")
            o = {"id": f"n{len(joints)}", "letter": "", "kind": "encaje", "len_mm": round(float(np.linalg.norm(np.diff(Q, axis=0), axis=1).sum()) / (2 if area else 1)), "step": ("new", "upper"),
                 "what": "los montantes con las orejas de las alas" if area else "la lengüeta del ala de arriba con el travesaño",
                 "a": {"copy": ca, "facet": "f0", "pts": loc(ca, Q)}, "b": {"copy": cb, "facet": "f0", "pts": loc(cb, Q)}}
            if area:
                o["area"] = True
            joints.append(o)
    # --- pasos nuevos
    steps = {}
    for tag, o in (("lo", A), ("up", C)):
        for s in o["steps"]:
            steps[tag, s["key"]] = s
    copies = [c for o in (A, C) for p in o["parts"] for c in p["copies"]]
    nums = {c["id"]: p["num"] for o in (A, C) for p in o["parts"] for c in p["copies"]}
    n = geo.num
    info = m.info["bi"]
    pins = 2 * len(info["cabane"]["pins"])
    up_wing = [c["id"] for p in C["parts"] if not p["aux"] for c in p["copies"]]
    strut = info["strut_y"] is not None
    steps["new", "cabane"] = {"title": "Cabaña: lo que sujeta el ala de arriba", "wait": "Epoxi: un día entero.", "dir": [0.0, 1.0, 0.0], "text": " ".join([
        "Clava las dos tuercas de garra en su placa.", "Encaja el travesaño y esa placa entre las dos placas de lado, sin pegamento.",
        f"Pon los {pins} pasadores de 3 mm en los laterales: dicen dónde va cada placa.", "Si todo encaja, pégalo con epoxi: las placas, por fuera del cuerpo, y las lengüetas, en sus ranuras.",
        "Antes de que seque, prueba el ala de arriba: queda sola a su ángulo."])}
    steps["new", "upper"] = {"title": "El ala de arriba, a su sitio", "wait": "", "dir": [0.0, 0.0, 1.0], "moves": [{"name": "ala de arriba", "copies": up_wing, "dir": [0.0, 0.0, 1.0]}], "text": " ".join([
        "Mete la lengüeta del ala en el travesaño y apóyala en la cabaña.", "Atorníllala detrás con los dos tornillos de nailon."]
        + (["Atornilla un montante por lado a las orejas de las dos alas, por fuera.", "Si los agujeros no coinciden, no fuerces: mira cómo apoyan las alas."]
           + (["Donde quede un hueco entre el montante y la oreja, pon una arandela."] if info["strut"]["gap"] > 0.7 else []) if strut else [])
        + ["Vistas de frente, las dos puntas quedan a la misma altura."])}
    for k, tag in (("lo", "abajo"), ("up", "arriba")):
        for q in WING:
            s = steps.get((k, q))
            if s:
                s["title"] = f"Ala de {tag} · {s['title']}"
                if q == "tips" and strut:
                    g = info["ribs"]["wing" if k == "lo" else "wing2"]
                    s["text"] += f" Pega con epoxi las dos orejas del montante, una en cada mitad: en la costilla {src[(bi.UP if k == 'up' else '') + 'rib_' + str(g['i'])].num}, por la cara que mira " + \
                        ("a la punta." if g["side"] == "out" else "al centro.") + " La raya grabada marca su borde de delante."
    s = steps["up", "web"]
    for t in ("Separa las piezas por su número. ", "Las que llevan letra (a, b…) son trozos: pégalos ahora, de canto, sobre una mesa plana. "):
        s["text"] = s["text"].replace(t, "")
    s["text"] = "Se hace igual que la otra, con las piezas que dicen «ala de arriba». " + s["text"]
    s = steps["lo", "plates"]
    if s["text"].startswith("Pieza"):                           # (balsa_fold contaba aquí la cabaña y los montantes)
        s["text"] = s["text"].split(". ", 1)[1]
    s["nums"] = []
    s = steps["lo", "mount"]
    s["title"] = "Prueba el ala de abajo en su sitio"
    s["moves"][0]["name"] = "ala de abajo"
    s["text"] = s["text"].replace("la lengüeta del ala en", "la lengüeta del ala de abajo en")
    s = steps["lo", "film"]
    s["text"] = s["text"].replace("Quita el ala, lija", "Quita las dos alas y los montantes, lija")
    if info["cable"]:
        steps["lo", "gear"]["text"] += " Los cables de los alerones de arriba bajan por el agujero del techo."
    x = (pl["summary"].get("cg") or {}).get("x")
    if x:                                                       # se levanta por el ala de arriba, que es donde llegan los dedos
        s = steps["lo", "balance"]
        v = x - m.info["wing2"]["x_le"]
        old = f"Marca bajo el ala un punto a {n(round(pl['summary']['cg']['from_le']))} mm del borde de delante, a cada lado del cuerpo."
        s["text"] = s["text"].replace(old, f"Marca bajo el ala de arriba un punto a {n(round(v))} mm de su borde de delante, a cada lado del cuerpo.")
    # --- números de paso definitivos
    use = [k for k in ORDER if k in steps]
    num = {k: i for i, k in enumerate(use, start=1)}
    for o in (A, C):
        for p in o["parts"]:
            for k in ("trim", "until"):
                if k in p:
                    p[k] = num[p[k]]
        for e in o["extras"]:
            e["step"] = num[e["step"]]
    for c in copies:
        c["step"] = num[c["step"]]
    let, L = {}, []
    joints.sort(key=lambda j: (num[j["step"]], j["kind"] == "bisagra"))
    for j in joints:
        j["step"] = num[j["step"]]
        j["letter"] = let.setdefault((j["kind"], j["what"]), ff._letter(len(let)))
        L.append(j)
    out = []
    for k in use:
        s, i = steps[k], num[k]
        mine = [c["id"] for c in copies if c["step"] == i]
        o = {"n": i, "key": k[1] if k[0] != "up" else "up_" + k[1], **{q: v for q, v in s.items() if q not in ("n", "key")}}
        o["copies"], o["joints"] = mine, [j["id"] for j in L if j["step"] == i]
        o.setdefault("folds", [])
        o.setdefault("plan", 0)
        o["nums"] = sorted({nums[c] for c in mine} | set(o.get("nums") or []))
        out.append(o)
    bad = (A.get("debug") or []) + (C.get("debug") or [])
    res = {**A, "parts": A["parts"] + C["parts"], "joints": L, "steps": out, "extras": A["extras"] + C["extras"]}
    res.pop("debug", None)
    if bad:
        res["debug"] = bad
    return res
