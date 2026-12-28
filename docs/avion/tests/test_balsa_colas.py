"""BALSA: colas, alita de delante, ala de atrás y mandos (encargo C). `docs/avion/tests/heavy.sh .venv/bin/python -B docs/avion/tests/test_balsa_colas.py [tipo:min|def|max …] [--in] [--k40] [--rapido] [--real] [--ver carpeta]`
El repaso común (balsa_repaso) de cada avión con la cola de verdad y, mientras no haya otra cosa, el cuerpo de caja de hoy (sin mirar si le toca) y el ala de mentira.
--real: sin nada de mentira, con todas las familias de las tablas encendidas (también las que aún están en "on": false). --ver: dibuja la cola montada (tres vistas) en esa carpeta."""
import json
import os
import re
import sys
import traceback

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.abspath(os.path.join(HERE, "..", "..", "..")), HERE]
import numpy as np  # noqa: E402
from mech3d import balsa, balsa_body, balsa_caja, balsa_geo as geo, balsa_kit, foam_v3 as v3  # noqa: E402
import balsa_maniqui  # noqa: E402
import balsa_repaso as Q  # noqa: E402
import test_balsa_fit as Fit  # noqa: E402

BOX = {"id": "caja_libre", "de": "body", "mod": "balsa_body", "morro": True, "da": list(balsa_maniqui.ALL), "if": {}}
# tipo: huecos de mentira
CASES = {"sailplane_t": "wing", "amphibian": "wing", "seaplane": "wing", "delta_prop": "wing", "delta_edf": "wing",
         "pylon": "wing", "sailplane_v": "wing", "survey": "wing,body", "twin": "wing", "jet_twin_tail": "wing", "twin_boom": "wing,body", "canard": "", "tandem": "", "profile3d": "wing",
         **{t: "wing" for t in "aero3d warbird golden_racer gull warbird_gull easy_pusher cargo airliner jet_edf parasol triplane floatplane".split()}}


CON = {"canard": ("flecha", "caja_empuje"), "tandem": ("peine_largo", "caja_doble")}        # de los otros encargos, todavía apagadas en su tabla


def perfil_build(d, b, SS, F, wi, ctx):
    """Una plancha de prueba: tres capas de balsa de 4 con la forma del cuerpo de lado."""
    kit = ctx["kit"]
    X1 = kit.call(kit.one("tail"), "needs", kit, kit.one("tail"), b)["X1"]
    P0, S0, J0, info = _cuerpo(d, b, SS, F, wi, ctx)
    g = np.linspace(2.0, X1, 40)
    top, bot = (lambda x: float(F.zc(x) + F.ab(x)[1])), (lambda x: float(F.zc(x) - F.ab(x)[1]))
    L, t = [], geo.t_real(b, "balsa", 4)
    for i in range(3):
        q = [(x, bot(x)) for x in g] + [(x, top(x)) for x in g[::-1]]
        turn = i == 1                                           # la de en medio, con la veta cruzada
        p = geo.BPart(f"plank_{i + 1}", f"Capa {i + 1}", "side", "balsa", 4, b, geo.ccw([(z, -x) for x, z in q] if turn else q), split="butt")
        y = (i - 1.5) * t
        p.put(geo.frame((0, y + t, 0), (0, 0, 1), (-1, 0, 0)) if turn else geo.frame((0, y + t, 0), (1, 0, 0), (0, 0, 1)), both=False)
        L.append(p)
    J = [geo.joint(L[i], L[i].feat("m", "face", L[i].out), L[1], L[1].feat(f"m{i}", "face", L[1].out), "face", "blanca") for i in (0, 2)]
    info.update(X1=X1, ztop=top, zbot=bot, perfil={"part": L[1], "layers": L, "y": [-1.5 * t, 1.5 * t]})
    return L, [], J, info


_cuerpo = balsa_maniqui.body_build
balsa_maniqui.perfil_build = perfil_build


def fams(body=True):
    """Pone el cuerpo de caja de hoy delante de todos. Devuelve cómo quitarlo."""
    old = list(balsa_kit.FAMS)
    if body:
        balsa_body.Body.__init__, balsa_body.Body.servo_tray, balsa_caja.Caja.servo_tray, balsa_caja.Caja.doublers = _sin_refuerzo, _bandeja, _bandeja, lambda self: None
        balsa_body.Body.wing_plate = balsa_caja.Caja.wing_plate = lambda self, *a: setattr(self, "plate_z", (0.0, 3.0))      # (los tornillos del ala tampoco)
        plank = {"id": "plancha_prueba", "de": "body", "mod": "balsa_maniqui", "fn": "perfil", "da": ["asiento", "bayoneta", "perfil", "cola"], "pide": {"tail": ["perfil"]}, "if": {"body": ["profile"]}}
        balsa_kit.FAMS[:] = [plank, dict(BOX, **{"if": {"body": {"no": ["profile"]}}})] + [f for f in old if f["de"] != "body"]
    return lambda: balsa_kit.FAMS.__setitem__(slice(None), old)


_ala = balsa_maniqui.wing_build


def _apoyada(d, b, SS, F, ctx):
    """El ala de mentira, pero apoyada en su asiento: aquí no se prueba la unión del ala."""
    r = _ala(d, b, SS, F, ctx)
    r[3]["union"] = {"kind": "asiento"}
    return r


balsa_maniqui.wing_build = _apoyada
_init, _tray = balsa_body.Body.__init__, balsa_caja.Caja.servo_tray


def _sin_refuerzo(self, *a, **k):
    """El cuerpo de prueba va sin refuerzo del lateral: aquí sólo importa de la cola para atrás."""
    _init(self, *a, **k)
    self.dbl = 0.0


def _bandeja(self):
    """…y, si no caben dos servos en paralelo, sin su bandeja (el sitio de los servos se publica igual)."""
    x0 = self.xm + self.tp + 0.05
    x1 = min(self.x3 - 0.05, x0 + 38.0)
    x = (x0 + x1) / 2
    if min(self.H.inner(x0), self.H.inner(x1)) >= 22:
        return _tray(self)
    self.servo = {"x": x, "z": (self.H.bot(x) + self.H.top(x)) / 2, "y": 8.0, "x0": x0, "x1": x1, "room": 1}


MIO = r"no sale|alita|varilla|tail|elevator|rudder|canard|w2_|no aguanta|armado|sin inglés|Error|File|\\^|raise"
COL = {"side": "#b9c4d6", "former": "#a5672a", "tray": "#d8c48a", "deck": "#d5dfc4", "htail": "#228899", "vtail": "#7744aa", "ctrl": "#e08020", "rib": "#c9b48a", "web": "#c9b48a", "rod": "#111111", "spar": "#cc3333", "tri": "#55aa55"}


def draw(m, out, x0=None, pat=None):
    """Tres vistas y una de tres cuartos de la parte de atrás."""
    from PIL import Image, ImageDraw
    P = [p for p in [*m.parts, *m.sticks] if p.sols and p.group not in ("gauge", "coupon")]
    mine = [p for p in P if p.peso == "Cola" or p.id in ("htail", "vtail", "elevator", "rudder")] if pat is None else [p for p in P if any(k in p.id for k in pat)]
    V = np.vstack([s.mesh()[0] for p in mine for s in p.sols])
    lo, hi = V.min(0) - 25, V.max(0) + 25
    hi[1] = max(hi[1], -lo[1])
    lo[1] = -hi[1]
    W = 1000
    im = Image.new("RGB", (2 * W, 1500), "white")
    dr = ImageDraw.Draw(im)
    a, e = np.radians(35), np.radians(28)
    iso = lambda q: np.c_[-q[:, 0] * np.sin(a) + q[:, 1] * np.cos(a), (q[:, 0] * np.cos(a) + q[:, 1] * np.sin(a)) * -np.sin(e) + q[:, 2] * np.cos(e)]
    views = [(lambda q: q[:, [0, 2]], 0, 0), (lambda q: q[:, [1, 2]], W, 0), (lambda q: q[:, [0, 1]] * (1, -1), 0, 750), (iso, W, 750)]
    box = np.array([(x, y, z) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])])
    for f, ox, oy in views:
        B = f(box)
        b0, k = B.min(0), min((W - 40) / np.ptp(B[:, 0]), 710 / np.ptp(B[:, 1]))
        for p in sorted(P, key=lambda p: p in mine):
            for s in p.sols:
                E = s.mesh()[2] if not isinstance(s, v3.Rod) else np.c_[s.P[:-1], s.P[1:]]
                if not len(E):
                    continue
                for sg in ((1, -1) if getattr(s, "both", False) else (1,)):
                    A, C = E[:, :3] * (1, sg, 1), E[:, 3:] * (1, sg, 1)
                    n = 6
                    for i in range(n):                          # a trocitos, para cortar por la caja
                        q, r = A + (C - A) * i / n, A + (C - A) * (i + 1) / n
                        ok = ((q > lo) & (q < hi) & (r > lo) & (r < hi)).all(1)
                        for u, w in zip((f(q[ok]) - b0) * k, (f(r[ok]) - b0) * k):
                            dr.line([(ox + 20 + u[0], oy + 730 - u[1]), (ox + 20 + w[0], oy + 730 - w[1])], fill=COL.get(p.group, "#999999") if p.mat != "birch" else "#a5672a", width=2 if p.group == "rod" else 1)
    im.save(out)


def giro(m, deg=25.0):
    """Cada mando de la cola, girado a los dos lados sobre su bisagra, no se mete en nada (los primeros 2 mm, que van en bisel, no cuentan). Los demás mandos están quietos."""
    bad, mine = [], [p for p in m.parts if p.id in ("elevator", "rudder", "ruddervator") and p.place]
    rest = [p for p in [*m.parts, *m.sticks] if p.group not in ("gauge", "coupon", "skin")]
    for p in mine:
        f = next(f for f in p.feats if f.id == "hinge")
        M = p.place[0][1]
        a, e = (f.pts[0], f.pts[1])
        A, E = (np.append(q, [p.tr / 2, 1.0]) @ M.T for q in (a, e))
        A, E = A[:3], E[:3]
        ax = (E - A) / np.linalg.norm(E - A)
        for s in p.sols:
            Q = s.sample(2.0, 0.1)
            r = Q - A
            far = np.linalg.norm(r - np.outer(r @ ax, ax), axis=1) > 0.5 * p.tr + 2.0
            Q = Q[far]
            for sg in (1, -1):
                c, n = np.cos(np.radians(deg)), sg * np.sin(np.radians(deg))
                r = Q - A
                W = A + r * c + np.cross(ax, r) * n + np.outer(r @ ax, ax) * (1 - c)
                for o in rest:
                    if o is p and not p.mirror or o.id == "elevator_joiner":
                        continue
                    for so in o.sols:
                        for my in ((1, -1) if getattr(so, "both", False) else (1,)):
                            if o is p and my == 1:
                                continue
                            k = Fit.within(so, W * (1, my, 1), 0.2)
                            if k.sum() > 6:
                                bad.append(f"tail: {p.id} girado {sg * deg:+.0f}° toca {o.id} ({int(k.sum())}, {np.round(W[k].mean(0), 0).tolist()})")
    return bad


def mandos(m):
    """Que cada mando tenga su servo y su cuerno, que nada estorbe a la varilla y que el tirón sea casi a escuadra con el cuerno."""
    k = m.info["kit"].one("control")
    if k is None:
        return "de siempre", giro(m) if m.info["kit"].one("tail").id != "maniqui" else []
    bad = [f"tail: la varilla toca {a} ({b})" for a, b in k.info.get("choques") or [] if b != "former" or "--real" in sys.argv]
    if len(k.info["servos"]) != len(k.info["mandos"]):
        bad.append(f"tail: {len(k.info['servos'])} servos y {len(k.info['mandos'])} mandos")
    for q in m.info["kit"].one("tail").info["mandos"]:
        if q.get("recta") and q.get("eje"):
            A, B, _ = q["recta"]
            e = np.array(q["eje"][0], float) + (np.array(q["eje"][1], float) - q["eje"][0]) * 0.5
            u = np.array(q["eje"][1], float) - q["eje"][0]
            u /= np.linalg.norm(u)
            r = B - e - u * ((B - e) @ u)                       # palanca del cuerno
            f = (A - B) / np.linalg.norm(A - B)
            f = f - u * (f @ u)
            s = abs(float(np.linalg.norm(np.cross(r, f)))) / np.linalg.norm(r)
            if s < 0.7 or not 8 < np.linalg.norm(r) < 20:
                bad.append(f"tail: el cuerno de {q['id']} tira torcido ({s:.2f}, palanca {np.linalg.norm(r):.1f})")
    return [q["id"] for q in k.info["mandos"]], bad + giro(m)


def main(a):
    todo = [q for q in a if ":" in q and q[0] != "-"] or [f"{t}:{z}" for t in CASES for z in ("min", "def", "max")]
    opt = {}
    if "--in" in a:
        opt["units"] = "in"
    if "--k40" in a:
        opt["machine"] = "k40"
    ver, n = a[a.index("--ver") + 1] if "--ver" in a else None, 0
    for c in todo:
        t, z = c.split(":")
        man = () if "--real" in a else tuple(x for x in CASES[t].split(",") if x) + ("power", "gear", "link")
        undo = fams("--real" not in a and t not in CON)
        bad, st = [], {}
        try:
            raw = Q.design(t, z, **opt)
            bad, st = Q.repaso(raw, man, "--rapido" in a, con=[f["id"] for f in balsa_kit.FAMS] if "--real" in a else CON.get(t, ()), ingles="--ingles" in a)
            if "--real" not in a:                               # con el cuerpo de prueba sólo cuenta lo que toca a lo mío
                bad = [q for q in bad if re.search(MIO, q) and not re.search(r"battery_tray|servo_tray|deck_top|hatch|rib_\d", q)]
            if "piezas" in st:
                u2 = balsa_maniqui.put(man) if man else None
                on = [f for f in balsa_kit.FAMS if f.get("on") is False and ("--real" in a or f["id"] in CON.get(t, ()))]
                for f in on:
                    f["on"] = True
                m = balsa.full(raw)[1]
                for f in on:
                    f["on"] = False
                st["mandos"], more = mandos(m)
                bad += more
                if ver:
                    draw(m, f"{ver}/{t}_{z}.png")
                u2 and u2()
        except Exception as e:                                  # noqa: BLE001 (que siga con los demás)
            bad = [f"{type(e).__name__}: {e}", *traceback.format_exc().splitlines()[-4:-1]]
        finally:
            undo()
        n += bool(bad)
        print(f"{'MAL ' if bad else 'bien'} {c} {json.dumps({k: v for k, v in st.items() if k not in ('pasos',)}, ensure_ascii=False)}", flush=True)
        for q in bad[:14]:
            print("     ✗", q[:260])
    print("TODO BIEN" if not n else f"{n} aviones con fallos")
    return bool(n)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
