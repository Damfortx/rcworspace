"""BALSA: las hojas del plano a escala real que sólo lleva un biplano (se suman a las de `balsa_pdf`): el ala de arriba, y la cabaña y los montantes de lado."""
import numpy as np

from mech3d import balsa_bi as bi, balsa_geo as geo, balsa_pdf as bp


def figs(model, book):
    """Los dibujos del plano: primero los de siempre (ala de abajo, cuerpo y cola) y luego los del ala de arriba y lo que las une."""
    up = lambda q: q.id.startswith(bi.UP)
    sub = lambda f, info: geo.Model([p for p in model.parts if f(p) and p.group != "strut"], [s for s in model.sticks if f(s)], [], info, [])
    lo = sub(lambda q: not up(q), {k: v for k, v in model.info.items() if k not in ("wing2", "bi")})
    hi = sub(up, {"wing": model.info["wing2"]})
    out = bp._figs(lo, book)
    W = bp._where(hi)["wing"]
    two = [bp._wing_fig(hi, W, k) for k in "RL"]
    n = len([f for f in out[:2] if f.title.startswith("Semiala")])
    for tag, L in (("Ala de abajo", out[:n]), ("Ala de arriba", two)):
        for f, k in zip(L, ("derecha", "izquierda")):
            f.title = f"{tag}: mitad {k}"
    return out[:n] + two + out[n:] + [f for f in (_mount(model),) if f]


def _mount(model):
    """Cabaña y montante vistos de lado, con las costillas en su sitio: para comprobar el ángulo y el decalaje antes de pegar."""
    f = bp.Fig("Cabaña y montantes, vistos de lado", "El morro va a la izquierda. Comprueba aquí el ángulo de las dos alas antes de pegar.")
    to = lambda P: np.asarray(P, float).reshape(-1, 3)[:, [0, 2]]
    tags = bp._Tags(f)
    q = model.info["bi"]["ribs"]
    ghost = [f"{pre}rib_{k}" for pre, w in (("", "wing"), (bi.UP, "wing2")) for k in {1, *([q[w]["i"]] if q[w] else [])}]
    for p in model.parts:
        if p.id in ghost:
            for C, m, w0, w1 in bp._solids(p)[0][:1]:
                Q = C[0] if p.final is None else p.final            # ya sin pies
                f.line(to(m.pos(Q[:, 0], Q[:, 1], w0)), "ref", True)
    H = model.info["body"]["_hull"]                              # el cuerpo, sólo donde va la cabaña: así cabe en una hoja o dos
    x = np.linspace(*model.info["bi"]["cabane"]["x"], 30)
    f.line(np.c_[x, H.top(x)], "ref")
    f.line(np.c_[x, H.bot(x)], "ref")
    for p in model.parts:
        if p.group == "strut":
            Q = bp._view(f, p, to, np.array([0, 1.0, 0]))
            if Q is not None:
                tags.put(Q, p.num)
    return f.close() if f.lines else None
