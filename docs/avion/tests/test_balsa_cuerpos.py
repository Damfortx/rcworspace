"""BALSA, encargo B: cuerpos, motores, tren y agua (balsa_caja, balsa_gondola, balsa_turbina, balsa_agua, balsa_perfil).
    docs/avion/tests/heavy.sh .venv/bin/python -B docs/avion/tests/test_balsa_cuerpos.py [tipo:tam …] [--b '{"units":"in"}'] [--rapido] [--ingles] [--solo-mios]
Cada tipo entero, con su cuerpo, su motor y su tren. Si alguna parte de otro encargo (ala o cola) no sale a ese tamaño, se llena con lo más parecido: el ala de costillas de
siempre donde se apoya en el cuerpo, y piezas de mentira (balsa_maniqui) en lo demás. --solo-mios: aunque existan, no usa las familias de los otros."""
import json
import os
import re
import sys

sys.dont_write_bytecode = True
sys.path[:0] = [os.path.abspath(os.path.join(os.path.dirname(__file__), *[".."] * 3)), os.path.dirname(os.path.abspath(__file__))]
import balsa_maniqui as MQ  # noqa: E402
import balsa_repaso as RP  # noqa: E402
from mech3d import balsa, balsa_kit as bk, balsa_wing  # noqa: E402

TIPOS = ("aero3d pylon warbird golden_racer gull warbird_gull easy_pusher sailplane_v sailplane_t survey twin_boom twin cargo airliner jet_edf delta_edf jet_twin_tail "
         "delta_prop canard tandem parasol triplane floatplane seaplane amphibian profile3d").split()
MIOS = [f["id"] for f in bk.FAMS if f.get("mod") in ("balsa_caja", "balsa_gondola", "balsa_turbina", "balsa_agua", "balsa_perfil")]


def ala_size(d, S, F, b, acro=False, kit=None, comp=None):
    """El ala de hoy si vale para esa forma; si no, la de mentira (que lleva un tubo)."""
    t = comp.t
    if t["role"] != "middle" and t["seat"] in ("alta", "baja") and t["shape"] in ("trap", "panels") and t["breaks"] == 0 and t["band"] and t["theta"] < 12 and not t["fw"]:
        z = balsa_wing.size(d, S, F, b, acro)
        if z["bad"] is None and z["left"] >= 25:
            return dict(z, real=True, use={})
    z = dict(MQ.wing_size(d, S, F, b, acro, kit, comp), real=False)
    return dict(z, paso=(S.x0, S.x0 + S.cr), z=S.z0 - 2.0, t=5.0) if t["role"] == "canard" else z


def ala_build(d, b, SS, F, ctx):
    if ctx["size"].get("real"):
        P, S, J, i = balsa_wing.build(d, b, SS, F, {k: v for k, v in ctx.items()})
        return P, S, J, dict(i, union={"kind": "asiento"})
    P, S, J, i = MQ.wing_build(d, b, SS, F, ctx)
    if ctx["comp"].t["role"] == "canard" or ctx["comp"].t["seat"] == "aire" or ctx["comp"].t["role"] == "middle":
        i["union"] = {"kind": "ranura" if ctx["comp"].t["role"] == "canard" else "aire"}
    return P, S, J, i


MQ.ala_size, MQ.ala_build = ala_size, ala_build


BIEN = (r"pylon_board.*skin_|skin_.*pylon_board",)               # las lengüetas del pilón atraviesan la chapa por sus ranuras (la chapa curva se dibuja sin agujeros)


def pon(mios=False):
    """Enciende lo mío y mete el relleno detrás de lo que haya. Devuelve cómo dejarlo como estaba."""
    old = list(bk.FAMS)
    on = [f for f in old if (f["id"] in MIOS or not mios) and f.get("on") is False]
    fake = [{"id": "maniqui_ala", "de": "wing", "mod": "balsa_maniqui", "fn": "ala", "da": list(MQ.ALL), "if": {}, "span": [1, 9999]}] + [
        {"id": "maniqui", "de": q, "mod": "balsa_maniqui", "fn": "nada", "da": list(MQ.ALL), "if": {}} for q in ("tail", "link")]
    for f in on:
        f["on"] = True
    bk.FAMS[:] = [f for f in old if not mios or f["de"] in ("body", "power", "gear") or f.get("clasica")] + fake

    def quita():
        bk.FAMS[:] = old
        for f in on:
            f["on"] = False
    return quita


def prueba(tipo, tam, mios=False, **k):
    """repaso() con lo mío de verdad y lo de los demás, si hace falta, de mentira."""
    raw = RP.design(tipo, tam, **k.pop("b", {}))
    quita = pon(mios) if mios or not balsa.support(raw)["ok"] else lambda: None      # (si ya sale con las familias de verdad, sin relleno)
    try:
        bad, st = RP.repaso(raw, bien=BIEN, **k)
    except ValueError as e:                                     # el láser no acepta un contorno: cuál es
        m = balsa.full(raw)[1]
        bad, st = [f"láser: {e}"] + RP.F.shapes(m) + RP.F.joints(m), {}
    finally:
        quita()
    falso = [q.split(":")[0] for q in st.get("familias", []) if "maniqui" in q]
    if any(q.startswith("wing") for q in falso) or "tail" in falso:      # con piezas de mentira ni pesa ni equilibra como el de verdad
        bad = [q for q in bad if not re.search(r"plomo:|peso:|side\.tail: huérfana|(w\d_)?rib_\d+.*(side|former|deck)|(side|former|deck).*(w\d_)?rib_\d|«maniqui", q)]
    return bad, st


if __name__ == "__main__":
    a = sys.argv[1:]
    arg = lambda k, v=None: a[a.index(k) + 1] if k in a else v
    todo = [q for q in a if re.fullmatch(r"[a-z_0-9]+:(min|def|max)", q)] or [f"{t}:{z}" for t in TIPOS for z in ("min", "def", "max")]
    n = 0
    for c in todo:
        t, z = c.split(":")
        try:
            bad, st = prueba(t, z, "--solo-mios" in a, b=json.loads(arg("--b", "{}")), rapido="--rapido" in a, ingles="--ingles" in a)
        except Exception as e:
            import traceback
            bad, st = [f"se cae: {type(e).__name__}: {e} · {traceback.extract_tb(e.__traceback__)[-1]}"], {}
        n += bool(bad)
        print(f"{'MAL ' if bad else 'bien'} {c} {st}", flush=True)
        for q in bad[:15]:
            print("     ✗", q)
    print("TODO BIEN" if not n else f"{n} con fallos")
    sys.exit(bool(n))
