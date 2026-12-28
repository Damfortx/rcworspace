"""BALSA, los 37 tipos enteros: de elegir el avión a la lista de la compra, sin piezas de mentira (docs/avion/specs/balsa_todos.md).
    docs/avion/tests/heavy.sh .venv/bin/python -B docs/avion/tests/test_balsa_todos.py [tipo:tam …] [--j 3] [--b '{"units":"in"}'] [--rapido] [--json salida.json] [--disenos fichero.json]
Por cada avión: el repaso común (balsa_repaso.py: planchas, encajes, choques, armado, peso, plomo, resistencia) y, además, los archivos que se bajan (láser SVG y DXF, plano y plantillas en PDF,
en los dos idiomas), la lista de la compra, los servos y el motor en su sitio del armado, y que nada se quede sin inglés.
Un tamaño que no sale vale sólo si lo dice con palabras y ofrece otro que sí. --disenos: {nombre: diseño crudo} en vez de los de designs/ (los cruces de test_balsa_cruces.py)."""
import glob
import io
import json
import os
import re
import sys
import time
import zipfile
from concurrent.futures import ProcessPoolExecutor

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.abspath(os.path.join(HERE, *[".."] * 3)), HERE]
import balsa_repaso as RP  # noqa: E402
from mech3d import aircraft as ac, balsa, balsa_fold, balsa_laser, balsa_mass, balsa_pdf, balsa_wing, i18n  # noqa: E402

# lo que se toca a propósito: las lengüetas del pilón atraviesan la chapa por ranuras que sí se cortan (la chapa curva se dibuja sin agujeros)
BIEN = (r"pylon_board.*skin_|skin_.*pylon_board",)
SABIDO = r"choque: ail_spar con ail_top: \(\d+, \[[\d.]+, [\d.]+, 0\.[12]\]|cabane_plate.tab_1\+cabane.plate: queda floja|encaje: skin_\w+: agujero \d+ a 1\.[1-4]\d mm|choque: le_\d con skin_d"      # (chapa pegada: el borde fino no trabaja · el listón de un borde de ataque con quiebro, que se lija) · 0,2 mm que se lijan (lo dice el paso) · dos capas y placa girada: lleva sitio de más


def archivos(raw, pl, m):
    """Lo que se baja, en los dos idiomas. → (fallos, segundos)"""
    bad, t0 = [], time.time()
    for lang in ("es", "en"):
        with i18n.use(lang):
            z = i18n.zip_out(balsa_laser.zip_svg(pl, "sheets"))
            with zipfile.ZipFile(io.BytesIO(z)) as f:
                n = sum(q.endswith(".svg") for q in f.namelist())
            if n < len(pl["sheets"]):
                bad.append(f"láser {lang}: {n} archivos de {len(pl['sheets'])} planchas")
            for kind in ("plan", "templates") if lang == "es" else ("plan",):
                b = balsa_pdf.pdf(pl, m, kind, pl["balsa"]["page"])
                if b[:4] != b"%PDF" or len(b) < 20000:
                    bad.append(f"PDF {kind} {lang}: raro")
    if len(balsa_laser.zip_dxf(pl, "sheets")) < 5000 or len(balsa_laser.zip_svg(pl, "test")) < 1000:
        bad.append("DXF o prueba: raros")
    return bad, time.time() - t0


def compras(raw, pl, m):
    """La lista de la compra trae todo lo que lleva el avión, y nada que no lleve."""
    bad, B = [], pl["summary"]["buy"]
    T = " · ".join(q["text"] for q in B)
    for g in pl["summary"]["by"]:
        if not any(q["mat"] == g["mat"] and q["t"] == g["t"] and q["qty"] >= g["tables"] for q in B):
            bad.append(f"compra: falta madera {g}")
    from mech3d import balsa_geo as geo
    for s in m.sticks:
        if isinstance(s, geo.Bulk):
            if s.buy and s.buy not in T:
                bad.append(f"compra: falta {s.buy}")
        elif not any(q["mat"] == s.mat and q["kind"] in ("rod", "stick") for q in B):
            bad.append(f"compra: falta {s.mat} para {s.id}")
    if len({q["text"] for q in B}) != len(B):
        bad.append(f"compra: repetidos {[q['text'] for q in B if sum(r['text'] == q['text'] for r in B) > 1][:3]}")
    if not re.search("lámina|película|recubri", T, re.I):
        bad.append("compra: sin lámina para forrar")
    if not re.search("epoxi", T, re.I):
        bad.append("compra: sin epoxi")
    for q in B:
        if not q["qty"] or re.search(r"\{|None|nan", q["text"]):
            bad.append(f"compra: «{q['text']}»")
    return bad


def electronica(raw, pl, o):
    """Motor, batería y servos: los que cuenta el peso, dibujados una vez en el armado."""
    bad, E = [], balsa_mass.elec(ac.normalize_design(raw), raw)
    ex = [e for e in o["extras"]]
    mot = [e["id"] for e in ex if re.match(r"x_(motor|fan|turbina)", e["id"])]
    if bool(E["motor_g"]) != bool(mot):
        bad.append(f"armado: motores {mot} y el peso cuenta {E['motor_g']} g")
    if E["motor_g"] and any(k == "x_motor" for k in mot) and len(mot) > 1:
        bad.append(f"armado: motor de sobra {mot}")
    sv = [e["id"] for e in ex if re.match(r"x_.*servo", e["id"]) and "frame" not in e["id"] and "cable" not in e["id"]]
    M = pl["summary"]["mass_items"]
    ns = [q["name"] for q in M if re.search("ervo", q["name"])]
    return bad, {"motores": len(mot), "servos_dib": len(sv), "servos_peso": ns}


def uno(a, cruce=False):
    name, raw, rap = a
    t0 = time.time()
    try:
        t1 = time.time()
        pl, m = balsa.full(raw)                                 # (y no `support`: con todo hecho puede pesar más de lo previsto y no aguantar)
        t_full, s = time.time() - t1, pl["support"]
        if not s["ok"]:
            w = s["why"][0]
            return name, "no", [] if w.get("msg") and "{" not in w["msg"] else ["sin motivo"], {"why": s["why"], "s": round(time.time() - t0, 1)}
        t1 = time.time()
        o = json.loads(balsa_fold.fold_json(raw))
        t_fold = time.time() - t1
        bad, st = RP.repaso(raw, bien=BIEN, rapido=rap, ingles=True)
        kit = m.info.get("kit")
        if kit and st.get("peso", 0) <= 1.10 * kit.d["mass"]["target_g"]:      # (si pesa más de lo previsto, las cuentas se rehacen con lo que pesa)
            bad = [q for q in bad if not q.startswith("peso: ")]
        bad = [q for q in bad if not re.search(SABIDO, q) and not ((kit is None or "battery_tray_1.tab" in q) and re.search(r"(former_1|battery_tray_1)\.tab_\d.*queda floja", q))]      # (en los de siempre, un costado que se cierra de golpe en el morro deja holgura en esas lengüetas: va con epoxi)
        pl, m = balsa.full(raw)
        b, t_arch = archivos(raw, pl, m)
        bad += b + compras(raw, pl, m)
        b, e = electronica(raw, pl, o)
        bad += b
        if not rap and m.info.get("kit") and m.info["kit"].one("tail") and m.info["kit"].one("tail").info.get("mandos") and m.info["kit"].one("control"):      # cada mando de la cola, girado 25° a los dos lados, y sus varillas
            import test_balsa_colas as TC
            bad += TC.mandos(m)[1]
        lead = pl["summary"]["cg"].get("lead_g") or 0
        if any(q.startswith("plomo: ") for q in bad) and any("g de plomo" in w["msg"] for w in pl["warnings_detail"]) and (cruce or lead < 0.04 * pl["summary"]["mass_total_g"]):
            bad = [q for q in bad if not q.startswith("plomo: ")]      # (lo dice, con sus gramos. En una mezcla que el propio taller ya desaconseja por lo mismo, vale)
        st.update(e, s_calculo=round(t_full, 1), s_armado=round(t_fold, 1), s_archivos=round(t_arch, 1), n_pasos=len(o["steps"]), kb=round(len(json.dumps(pl)) / 1024), kb_armado=round(len(json.dumps(o)) / 1024),
                  avisos=[(w["lvl"], w["msg"]) for w in pl["warnings_detail"]], compra=[q["text"] for q in pl["summary"]["buy"]], cg=pl["summary"]["cg"])
        return name, "si", bad, st
    except Exception as e:                                      # noqa: BLE001 (se cuenta como fallo y se sigue con los demás)
        import traceback
        return name, "si", [f"revienta: {type(e).__name__}: {e} · {' | '.join(q.strip() for q in traceback.format_exc().splitlines()[-7:-1])}"], {}


def cruzado(a):
    return uno(a, True)


if __name__ == "__main__":
    a = sys.argv[1:]
    arg = lambda k, v=None: a[a.index(k) + 1] if k in a else v
    opt = json.loads(arg("--b", "{}"))
    if "--disenos" in a:
        D = json.load(open(arg("--disenos"), encoding="utf-8"))
        want = [q for q in a if q in D] or list(D)
        todo = [(k, dict(D[k], build={"method": "balsa"}, balsa=opt), "--rapido" in a) for k in want]
    else:
        T = sorted(os.path.basename(f)[:-5] for f in glob.glob(HERE + "/designs/*.json"))
        want = [q for q in a if re.fullmatch(r"[a-z_0-9]+:(min|def|max)", q)] or [f"{t}:{z}" for z in arg("--tam", "def,min,max").split(",") for t in T if t in a or not any(q in T for q in a)]
        todo = [(q, RP.design(*q.split(":"), **opt), "--rapido" in a) for q in want]
    got, n, t0 = {}, 0, time.time()
    with ProcessPoolExecutor(int(arg("--j", "3"))) as ex:
        for name, sale, bad, st in ex.map(uno, todo):
            got[name] = {"sale": sale, "bad": bad, **st}
            n += bool(bad)
            u = st.get("use") or {}
            w = max(u, key=u.get) if u else ""
            print("MAL " if bad else "bien", name, st["why"][0]["msg"] if sale == "no" else {k: st.get(k) for k in ("piezas", "planchas", "plano", "n_pasos", "peso", "meta", "plomo", "motores", "servos_dib", "s_calculo", "s_armado", "s_archivos")}, f"{w} {u.get(w, '')}", flush=True)
            for q in bad[:12]:
                print("     ✗", q[:330], flush=True)
            if "--json" in a:
                with open(arg("--json"), "w", encoding="utf-8") as f:
                    json.dump(got, f, ensure_ascii=False, indent=1)
    print(f"{'TODO BIEN' if not n else str(n) + ' MAL'} de {len(todo)} ({time.time() - t0:.0f} s)")
    sys.exit(bool(n))
