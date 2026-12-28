"""Tercera forma de hacer el avión: BALSA, para cortadora láser o cúter. Especificación: docs/avion/specs/balsa_spec.md.

Aquí: los parámetros (`balsa_params`), si un avión sale o no y por qué (`support`), y la orquesta (`full`, `plans`, `plans_json`).
Las piezas las hacen balsa_wing, balsa_body y balsa_tail; las planchas y archivos, balsa_sheets, balsa_laser y balsa_pdf; el armado, balsa_fold.
Nadie ha cortado ni volado nada de esto: la página lo dice («Beta»).
"""
import copy
import hashlib
import json
import math
import threading
from collections import OrderedDict

from mech3d import aircraft as ac, balsa_bi, balsa_geo as geo, balsa_kit, foamboard as fb

RULES, MATS, DATA = geo.RULES, geo.MATS, geo.DATA
MSG = DATA["msgs"]
_cache = OrderedDict()
_lock = threading.Lock()


# ------------------------------------------------------------------------------------------------------------ parámetros
def balsa_params(raw):
    """Bloque «balsa» del diseño crudo (normalize_design lo descarta), relleno y acotado (§4.1).
    Se puede volver a pasar lo que devuelve: da lo mismo. `t_real` se calcula siempre aquí (medido > cupón > nominal); lo que venga en él se ignora."""
    raw = raw if isinstance(raw, dict) else {}
    q = raw.get("balsa") if isinstance(raw.get("balsa"), dict) else {}
    D, L = DATA["defaults"], DATA["limits"]
    units = "in" if q.get("units") == "in" else "mm"
    base = dict(D, **D["in"]) if units == "in" else D

    def pair(k, lim):
        v = q.get(k)
        v = v if isinstance(v, (list, tuple)) and len(v) == 2 else base[k]
        return [round(ac._f(v[i], base[k][i], *lim[i]), 1) for i in (0, 1)]
    M = {m["id"]: m for m in DATA["machines"]}
    knife = q.get("cut") == "knife"
    mac = q.get("machine") if q.get("machine") in M else D["machine"]
    o = {"cut": "knife" if knife else "laser", "machine": mac, "units": units,
         "bed": None if knife else pair("bed", [L["bed"]] * 2) if mac == "own" else [float(v) for v in M[mac]["bed"]],
         "table": pair("table", L["table"]), "ply": pair("ply", L["ply"])}
    # --- cupón: {grosor: [ranura que entra justa, lo que mide la fila de 10 cuadros]}
    C, cut = DATA["coupon"], {}
    sizes = [(m, s) for m in ("balsa", "ply", "birch") for s in MATS[m]["sizes"]]
    given = q.get("coupon") if isinstance(q.get("coupon"), dict) and not knife else {}
    for m, s in sizes:
        v = given.get(geo.key(m, s))
        if isinstance(v, (list, tuple)) and len(v) == 2 and isinstance(v[0], str) and len(v[0]) == 1 and v[0].upper() in C["letters"]:
            row = ac._f(v[1], -1, -1e6, 1e6)
            k = (C["row"] - row) / C["count"]
            if L["kerf"][0] - 1e-9 <= k <= L["kerf"][1] + 1e-9:
                cut[geo.key(m, s)] = [v[0].upper(), round(row, 2)]
    kerf = {}
    gk = q.get("kerf") if isinstance(q.get("kerf"), dict) else {}
    for m in ("balsa", "ply", "birch"):
        got = [(C["row"] - v[1]) / C["count"] for k, v in cut.items() if k.startswith(m)]
        kerf[m] = 0.0 if knife else round(sum(got) / len(got) if got else ac._f(gk.get(m), M[mac]["kerf"], *L["kerf"]), 3)
    # --- grosores
    real, treal = {}, {}
    gr = q.get("real") if isinstance(q.get("real"), dict) else {}
    for m, s in sizes:
        k, t = geo.key(m, s), geo.t_nom(o, s)
        lo, hi = t * (1 - L["real"]), t * (1 + L["real"])
        v = t
        if k in cut:
            v = t + (C["letters"].index(cut[k][0]) - len(C["letters"]) // 2) * C["step"] + (C["row"] - cut[k][1]) / C["count"] - MATS[m]["hol"]
        if gr.get(k) is not None:
            v = real[k] = round(ac._f(gr[k], t, lo, hi), 3)
        treal[k] = round(min(max(v, lo), hi), 3)
    o.update(kerf=kerf, real=real, coupon=cut, tabs=ac._b(q.get("tabs"), False), page=fb.page_name(q.get("page") or base["page"]), t_real=treal)
    if o["page"] not in ("A4", "Letter", "Full"):
        o["page"] = base["page"]
    return o


# ------------------------------------------------------------------------------------------------------------ ¿sale este avión?
from mech3d.aircraft_mio import mio_de, version  # noqa: E402


def _acro(raw):
    """Acrobático (cuentas con 10 g): lo dice el tipo del asistente, que normalize_design descarta. Los que van entre medias (balsa.json «load_n») dan su número de g."""
    a = raw.get("assist") if isinstance(raw.get("assist"), dict) else {}
    t = a.get("type") if isinstance(a.get("type"), str) else None
    return DATA["load_n"].get(t) or t in DATA["acro"]


def _shape(d):
    """(códigos de lo que no deja hacerlo por la FORMA, superficies, cuerpo, Kit). Primero, las reglas de siempre; si por ellas no sale, las familias de
    balsa_kit. El Kit es None en los biplanos, que tienen su propio camino (balsa_bi)."""
    why, SS, F = _shape0(d)
    if why and d.get("type") in RULES["no_types"]:
        SS, F = ac.surfaces(d), ac.make_fus(d)
    if not why and balsa_bi.on(d):
        return ["bajo"] if balsa_kit.high_low(balsa_kit.traits(d, SS, F)) else why, SS, F, None
    far = [c for c in why if c in ("stack", "tilt")] if balsa_bi.on(d) else []
    if far:                                                     # dos alas demasiado juntas, separadas, corridas o giradas: las cuentas de la cabaña no valen, se haga como se haga
        return ["bajo"] if balsa_kit.high_low(balsa_kit.traits(d, SS, F)) else far, SS, F, None
    kit, no = balsa_kit.plan(d, SS, F)
    if why and kit is None and any(not f.get("clasica") for f in balsa_kit.FAMS):
        why = no                                                # (con familias nuevas, lo que falta de verdad)
    return why if kit is None else [], SS, F, kit


def _shape0(d):
    """Las reglas de siempre: las que repite balsaui.js con data/balsa.json (sin calcular el larguero)."""
    if d.get("type") in RULES["no_types"]:
        return ["family"], None, None
    w, why = d["wing"], []
    if any((d.get(k) or {}).get("on") for k in ("wing2", "wing3")) and not balsa_bi.on(d):       # dos alas, una encima de otra: balsa_bi
        why.append("wings")
    SS, F = ac.surfaces(d), ac.make_fus(d)
    S = SS["wing"]
    if w.get("shape", "trap") not in RULES["shapes"]:
        why.append("shape")
    if S.breaks:
        why.append("breaks")
    if not RULES["dihedral"][0] <= w["dihedral"] <= RULES["dihedral"][1]:
        why.append("dihedral")
    from mech3d import balsa_wing as bw
    P = bw.Panel(S, 1.0)
    if abs(P.theta) >= RULES["sweep_max"]:
        why.append("sweep")
    elif "shape" not in why and not bw.spar_band(P):
        why.append("shape")
    T = d.get("tail") or {}
    if T.get("type", "conventional") not in RULES["tails"] or not d["htail"]["on"] or not d["vtail"]["on"]:
        why.append("tail")
    if (d.get("engines") or {}).get("layout", "nose") not in RULES["engines"]:
        why.append("engine")
    f = d["fuselage"]
    if F is None or f.get("kind") in RULES["bodies_no"] or (f.get("booms") or {}).get("on"):
        why.append("body")
    elif bw.seat(S, F)["g"] > RULES["gap_max"]:
        why.append("height")
    if (f.get("twin") or {}).get("on"):
        why.append("twin")
    if (d.get("gear") or {}).get("kind", "none") in RULES["gears_no"]:
        why.append("gear")
    if balsa_bi.on(d):
        why += [c for c in balsa_bi.shape(d, SS, F) if c not in why]
    return why, SS, F


def _size(d, SS, F, b, acro, kit=None):
    """(código, cifra) de lo primero que falla por TAMAÑO, o None; y las medidas del ala."""
    from mech3d import balsa_wing as bw
    lo, hi = RULES["span"]
    span = d["wing"]["span"]
    if kit is not None and not kit.classic:
        for k in range(1, 12):                                  # si esta combinación no aguanta, la siguiente que encaje
            z = kit.size(b, acro)
            if z["bad"] is None:
                break
            first = z if k == 1 else first
            kit = balsa_kit.plan(d, SS, F, k)[0]
            if kit is None:
                z = first
                break
        return z["bad"], z
    z, bad = None, ("span", span)
    if lo <= span <= hi:
        z = balsa_bi.size(d, SS, F, b, acro) if balsa_bi.on(d) else kit.size(b, acro)
        bad = z["bad"] or (("side", round(z["left"], 1)) if z["left"] < RULES["side_min"] else None)
    for k in range(12) if bad else ():                          # como siempre no aguanta o se sale de medida: con las demás familias (carbono, tubos), si alguna sirve
        alt = balsa_kit.plan(d, SS, F, k)[0]
        if alt is None:
            break
        q = {"bad": 1} if alt.classic else alt.size(b, acro)
        if q["bad"] is None:
            return None, q
    return bad, z


def scaled(raw, k):
    """El mismo diseño (crudo) k veces más grande: medidas ∝ envergadura, peso ∝ su cuadrado. Para buscar el tamaño que sí sale."""
    q = copy.deepcopy(raw)
    q["cuts"] = {}
    keys = {"wing2": ("span", "root_chord", "tip_chord", "sweep", "x", "z"), "wing3": ("span", "root_chord", "tip_chord", "sweep", "x", "z"),
            "pod": ("x", "length", "width", "height", "z"), "winglets": ("height", "root_chord", "tip_chord", "sweep", "x_off"), "tail": ("fin_y",), "booms": ("y", "d", "x0", "x1", "z"),
            "engines": ("prop_d", "edf_d", "nac_d", "nac_len", "edf_len"),
            "wing": ("span", "root_chord", "tip_chord", "sweep", "x", "z"), "htail": ("span", "root_chord", "tip_chord", "sweep", "x", "z"),
            "vtail": ("height", "root_chord", "tip_chord", "sweep", "x", "z"), "fuselage": ("length", "width", "height", "nose", "tail_w", "tail_h")}
    num = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)
    for s, ks in keys.items():
        o = q.get(s) if isinstance(q.get(s), dict) else {}
        for f in ks:
            if num(o.get(f)):
                o[f] *= k
        for p in o.get("panels") or [] if isinstance(o.get("panels"), list) else []:
            for f in ("y", "chord", "x"):
                if isinstance(p, dict) and num(p.get(f)):
                    p[f] *= k
    f = q.get("fuselage") if isinstance(q.get("fuselage"), dict) else {}
    if isinstance(f.get("booms"), dict):                        # (las vigas pueden venir dentro del cuerpo)
        for k_ in keys["booms"]:
            if num(f["booms"].get(k_)):
                f["booms"][k_] *= k
    m = q.get("mass") if isinstance(q.get("mass"), dict) else {}
    if num(m.get("target_g")):
        m["target_g"] *= k * k
    return q


def _plain(raw):
    """Sin servos puestos a mano ni datos de foamboard: en balsa no cuentan."""
    if not isinstance(raw, dict):
        raise ValueError("el diseño debe ser un objeto JSON")
    return {k: v for k, v in raw.items() if k not in ("radio", "foam")}


def _fix_span(raw, span, b, acro):
    """Envergadura más cercana (de 50 en 50 mm) a la que el mismo diseño sí sale, o None."""
    base = copy.deepcopy(raw)
    d0 = ac.normalize_design(raw)                                # con los valores por defecto puestos, para que todo se escale
    for s in ("wing", *(k for k in ("wing2", "wing3") if (d0.get(k) or {}).get("on")), *(k for k in ("htail", "vtail") if k in d0), "fuselage", "mass"):
        base[s] = dict(base.get(s) if isinstance(base.get(s), dict) else {}, **{k: v for k, v in d0[s].items() if isinstance(v, (int, float)) and not isinstance(v, bool)})
    lo, hi = balsa_kit.span_of(d0) or balsa_kit.span_of(d0, True) or RULES["span"]
    for s in sorted(range(int(lo), int(hi) + 1, RULES["span_step"]), key=lambda s: (abs(s - span), s)):
        if abs(s - span) < 1:
            continue
        d = _madera(raw, ac.normalize_design(scaled(base, s / span)))
        why, SS, F, kit = _shape(d)
        if not why and _size(d, SS, F, b, acro, kit)[0] is None:
            return s
    return None


LIGERO = 0.78                                                   # en madera, los clásicos pesan entre 0,71 y 0,78 de lo que impresos; con esto, nunca menos de lo que pesan


def _madera(raw, d):
    """Con las medidas de fábrica de ahora (assist.v = 2), el peso previsto de los tipos clásicos es el de verdad del avión IMPRESO (antes se quedaba corto un 10 %):
    la estructura de madera se calcula con lo que pesa ella; el equipo, con el previsto. Los demás ya se pesan y se rehacen solos si pasan (full)."""
    a = raw.get("assist") if isinstance(raw.get("assist"), dict) else {}
    from mech3d import balsa_mass
    T = balsa_mass.type_of(raw)
    if version(a) >= 2 and "equipo_g" not in d["mass"] and T and not T.get("v3"):      # (por el TIPO: un planeador al que se le quita el motor sigue siendo de éstos)
        d["mass"] = dict(d["mass"], target_g=LIGERO * d["mass"]["target_g"], equipo_g=d["mass"]["target_g"])
    return d


def _check(raw, peso=None):
    """(support, d, b, SS, F, medidas del ala). peso = lo que ha pesado de verdad, si pasa de lo previsto: las cuentas van con él (y el equipo, el de siempre)."""
    raw = _plain(raw)
    d, b, acro = ac.normalize_design(raw), balsa_params(raw), _acro(raw)
    if peso:
        d["mass"] = dict(d["mass"], target_g=float(peso), equipo_g=d["mass"]["target_g"])
    _madera(raw, d)
    why, SS, F, kit = _shape(d)
    if why:
        return {"ok": False, "why": [{"code": c, "msg": MSG[c]} for c in why]}, d, b, SS, F, None
    bad, z = _size(d, SS, F, b, acro, kit)
    if bad is None:
        return {"ok": True, "why": []}, d, b, SS, F, z
    span = d["wing"]["span"]
    to = _fix_span(raw, span, b, acro)
    if to:
        k = "small_fix" if to > span else "big_fix"
        w = {"code": bad[0], "msg": MSG[k].replace("{}", str(round(to / 10))), "fix": {"span": to}}
    else:
        k = "small" if bad[0] in ("web", "side") or bad[0] == "span" and span < RULES["span"][0] else "big" if bad[0] in ("rod", "span") else "size"
        w = {"code": bad[0], "msg": MSG["cabane" if bad[0] == "cabane" else bad[0] if bad[0] in balsa_kit.OWN else k]}      # OWN: los que explica su familia con sus palabras
    return {"ok": False, "why": [w]}, d, b, SS, F, z


def support(d):
    """¿Sale en balsa? {ok, why: [{code, msg, fix?}]} (§1). d = el diseño CRUDO, como llega a la API (hacen falta `assist` y `balsa`)."""
    return _check(d)[0]


# ------------------------------------------------------------------------------------------------------------ todo junto
def build(d, b, SS, F, ctx):
    """Las piezas del avión entero, numeradas y ya partidas, y sus planchas: (Model, planchas, pesos). Orden fijo de §12."""
    kit = ctx["size"].get("kit")
    return kit.build(b, ctx) if kit is not None else balsa_bi.build(d, b, SS, F, ctx)


def full(raw):
    """(planos en JSON, Model). El Model es None si el avión no sale."""
    raw = _plain(raw)
    sup, d, b, SS, F, z = _check(raw)
    # (el 2 cambia cuando cambian las piezas o los pasos: así lo que alguien marcó como «Hecho» no cae en otro paso)
    k = hashlib.sha1(json.dumps([2, {q: v for q, v in d.items() if q != "paint"}, b, _acro(raw), *([mio_de(raw)] if mio_de(raw) else [])], sort_keys=True).encode()).hexdigest()[:16]
    with _lock:
        if k in _cache:
            _cache.move_to_end(k)
            return _cache[k]
    ctx = dict(fb._ctx(), raw=raw, acro=_acro(raw), size=z)
    if sup["ok"] and any(c["type"] == "flap" for c in d["wing"].get("controls") or []):
        ctx["warn"]("info", "En balsa los flaps van fijos: son parte del ala y no se mueven.")
    m, sheets, mass = build(d, b, SS, F, ctx) if sup["ok"] else (None, [], {})
    for _ in range(3):                                          # (familias) con madera, equipo y plomo pesa más de lo previsto: se calcula otra vez con lo que pesa, para que aguante eso
        kit = (z or {}).get("kit")
        if m is None or kit is None or kit.classic or mass["mass_total_g"] <= 1.05 * d["mass"]["target_g"]:
            break
        g = math.ceil(mass["mass_total_g"] * 1.03 / 10) * 10
        sup, d, b, SS, F, z = _check(raw, g)
        ctx = dict(fb._ctx(), raw=raw, acro=_acro(raw), size=z)
        if not sup["ok"]:
            m, sheets, mass = None, [], {}
            sup["why"] = [{"code": sup["why"][0]["code"], "msg": f"Con todo puesto pesaría unos {geo.num(round(g, -1))} g. " + MSG["size"]}]
            break
        ctx["warn"]("info", f"Pesa más de lo previsto: la madera va calculada para {geo.num(g)} g.")
        m, sheets, mass = build(d, b, SS, F, ctx)
    res = to_plans(d, b, sup, m, sheets, mass, ctx), m
    kit = (z or {}).get("kit")
    no = None if m is None or kit is None or kit.classic else "bateria" if (m.info.get("body") or {}).get("no_bat") else None if sound(res[0], m) else "encaje"
    if no:                                                      # una mezcla rara cuyas piezas no se pueden cortar, o sin sitio para la batería: se dice, nunca un plano malo
        sup = {"ok": False, "why": [{"code": no, "msg": MSG[no]}]}
        res = to_plans(d, b, sup, None, [], {}, dict(ctx, warns=[], buy=[])), None
    res[0]["hash"] = k
    with _lock:
        _cache[k] = res
        while len(_cache) > 8:
            _cache.popitem(last=False)
    return res


def sound(pl, m):
    """La última mirada a una mezcla de familias: que todo se pueda escribir para el láser y que ningún agujero se salga ni roce el borde de su pieza."""
    from mech3d import aircraft as ac_, balsa_laser
    try:
        balsa_laser.zip_svg(pl)
    except (ValueError, AssertionError):
        return False
    for p in m.parts:
        for i, h in enumerate(p.holes):
            if not geo.inside(h, p.out).all() or any(geo.inside(h[:1], q)[0] for k, q in enumerate(p.holes) if k != i):      # (ni un agujero dentro de otro: una ranura en el aire)
                return False
            if min(ac_._seg_dist(geo.arr(h), q, geo.arr(q)[[*range(1, len(q)), 0]]).min() for q in [p.out, *(p.holes[k] for k in range(len(p.holes)) if k != i)]) < 0.6:
                return False
    return True


def plans(raw):
    """Respuesta de POST /api/plane/balsa (§4.3)."""
    return full(raw)[0]


def plans_json(raw):
    return json.dumps(plans(raw), ensure_ascii=False, separators=(",", ":"))


# ------------------------------------------------------------------------------------------------------------ respuesta
def to_plans(d, b, sup, m, sheets, mass, ctx):
    parts, sticks = (m.parts, m.sticks) if m else ([], [])
    from mech3d import balsa_sheets
    # orden estable de lo que cada módulo apuntó: planchas por material y grosor
    by, used = OrderedDict(), {}
    for s in sheets:
        g = by.setdefault((s["mat"], s["t"]), {"mat": s["mat"], "t": s["t"], "tables": 0, "sheets": 0})
        g["sheets"] += 1
        g.setdefault("_s", []).append(s)
    for g in by.values():                                       # (tablas enteras de verdad: cada una da un número entero de trozos)
        S = g.pop("_s")
        g["tables"] = balsa_sheets.tables(S)
        used[g["mat"], g["t"]] = sum(1 / s["per"] for s in S)   # parte de tabla que se gasta: el 15 % de más va sobre esto (para dos piezas de abedul no hacen falta dos planchas)
    cut = sum(geo.length(p["pts"], True) for s in sheets for q in s["parts"] for p in q["paths"] if p["type"] == "cut")
    ws = ctx["warns"]
    from mech3d import balsa_servos
    summary = {"sheets": len(sheets), "by": list(by.values()), "cut_m": round(cut / 1000, 1), "mass_items": mass.get("mass_items", []),
               "mass_total_g": mass.get("mass_total_g", 0), "cg": mass.get("cg", {}), "buy": _buy(b, by.values(), sticks, ctx, used) if m else [], "materials": [],
               "steps": balsa_servos.pasos(_steps(d, parts, mass, (ctx.get("size") or {}).get("kit")), parts) if m else [], "notes": [DATA["beta"]] if m else []}
    summary["materials"] = [q["text"] for q in summary["buy"]]
    if m:                                                       # dónde ha quedado cada servo, leído de la madera ya cortada: es lo que se dibuja
        summary["servos"] = balsa_servos.marcos(m, d)
    return {"version": 1, "name": d["name"], "type": "balsa", "support": sup, "balsa": b, "hash": "", "sheets": sheets,
            "parts": [geo.part_json(p) for p in parts], "sticks": [geo.stick_json(s) for s in sticks], "joints": m.joints if m else [], "summary": summary,
            "warnings": [w["msg"] for w in ws], "warnings_detail": ws, "line_types": ["cut", "engrave", "ref", "text"], "model3d": geo.model3d(m) if m else []}


def _buy(b, by, sticks, ctx, used):
    """Lista de la compra: [{kind: board|ply|stick|rod|hardware|glue|cover, mat, t, size, qty, text}]. Tablas enteras + 15 %."""
    out = []
    n = geo.num
    for g in by:
        q = max(g["tables"], math.ceil(used[g["mat"], g["t"]] * RULES["buy_extra"] - 1e-6))
        w, h = b["table"] if g["mat"] == "balsa" else b["ply"]
        what = f"tabla{'s' if q > 1 else ''} de balsa" if g["mat"] == "balsa" else f"plancha{'s' if q > 1 else ''} de {MATS[g['mat']]['name'].lower()}"
        out.append({"kind": "board" if g["mat"] == "balsa" else "ply", "mat": g["mat"], "t": g["t"], "size": [w, h], "qty": q,
                    "text": f"{q} {what} de {n(g['t'])} mm ({n(w)} × {n(h)} mm)"})
    tot = OrderedDict()
    for s in sticks:                                            # listones de 1 m: los que hagan falta para cortar todos los largos
        if isinstance(s, geo.Bulk):
            continue
        tot.setdefault((s.mat, (s.d, s.d_in) if s.d_in else s.d or tuple(s.sec)), []).extend([s.length] * s.qty)
    for (mat, sec), Ls in tot.items():
        bars = []
        for q in sorted(Ls, reverse=True):
            i = next((i for i, r in enumerate(bars) if r >= q + 2), None)
            if i is None:
                bars.append(max(1000.0, math.ceil(q / 100) * 100.0) - q)
            else:
                bars[i] -= q + 2
        q = len(bars)
        ln = max(1000, math.ceil(max(Ls) / 100) * 100)
        if mat in ("tube", "steel"):
            what = f"tubo{'s' if q > 1 else ''} de carbono de {n(sec[0])} mm por fuera y {n(sec[1])} por dentro" if mat == "tube" else f"alambre{'s' if q > 1 else ''} de acero de {n(sec)} mm"
            out.append({"kind": "rod", "mat": mat, "t": None, "size": [ln, sec[0] if mat == "tube" else sec], "qty": q, "text": f"{q} {what}, de {ln} mm"})
            continue
        if mat == "carbon" and not isinstance(sec, (int, float)):
            out.append({"kind": "stick", "mat": mat, "t": None, "size": [ln, *sec], "qty": q, "text": f"{q} tira{'s' if q > 1 else ''} de carbono de {n(sec[0])} × {n(sec[1])} mm, de {ln} mm"})
            continue
        dim = f"Ø{n(sec)}" if isinstance(sec, (int, float)) else f"{n(sec[0])} × {n(sec[1])}"
        nm = {"carbon": "varilla", "pine": "listón"}.get(mat, "listón") + ("" if q == 1 else "s" if mat == "carbon" else "")
        nm = nm.replace("listón", "listones") if q > 1 else nm
        of = {"carbon": "de carbono", "pine": "de pino"}.get(mat, "de balsa")
        ln = max(1000, math.ceil(max(Ls) / 100) * 100)
        out.append({"kind": "rod" if mat == "carbon" else "stick", "mat": mat, "t": None, "size": [ln, sec] if isinstance(sec, (int, float)) else [ln, *sec], "qty": q,
                    "text": f"{q} {nm} {of} de {dim} mm, de {ln} mm"})
    for s in sticks:
        if isinstance(s, geo.Bulk) and s.buy:
            out.append({"kind": "hardware", "mat": None, "t": None, "size": None, "qty": s.qty, "text": s.buy})
    for q in ctx["buy"]:                                        # herrajes, pegamentos y lámina: los apuntan cuerpo, cola y peso con ctx["buy"].append(...)
        out.append(q if isinstance(q, dict) else {"kind": "hardware", "mat": None, "t": None, "size": None, "qty": 1, "text": str(q)})
    return out


def _steps(d, parts, mass, kit=None):
    """Los 16 pasos de §7 en texto corto (los que tocan). El detalle, con dibujos, lo da balsa_fold."""
    have = {p.group for p in parts}
    ids = {p.id for p in parts}
    if not parts:
        return []
    split = any(p.pieces for p in parts)
    ail = (d["wing"].get("ailerons") or {}).get("on")
    S = [("Separa las piezas por su número." + (" Las que llevan letra (a, b…) son trozos de una misma pieza: pégalos primero, de canto, sobre una mesa plana." if split else "")),
         "Semiala derecha: pon el alma de pie sobre el plano y mete las costillas desde arriba, sin pegamento. Comprueba la escuadra y pega.",
         "Pega la tapa de arriba del larguero, el listón del borde de ataque y el larguero de atrás.",
         "Pega las chapas de arriba. Déjala secar en la mesa, sin levantarla.",
         "Dale la vuelta sobre las cunas, corta los pies y pega la tapa de abajo y la chapa de abajo. Déjala secar en las cunas: aquí queda fija la forma del ala.",
         "Semiala izquierda: igual, en espejo.",
         "Une las dos semialas: varillas de carbono con epoxi, raíz contra raíz, y una punta levantada a su altura.",
         "Cierra el centro del ala, refuerza la unión con una tira de fibra de vidrio y lija con las plantillas.",
         "Alerones: pega las chapas, el listón y las costillitas; ponlos con cinta de tela." if ail else None,
         "Cuerpo: encaja la bandeja de la batería en las cuadernas en forma de U, por su lado abierto. Mételo todo en un lateral, sobre la mesa, y pon el otro, sin pegamento. Comprueba la escuadra y pega." if have & {"side", "former"} else None,
         "Pega los listones de las esquinas y el cortafuegos (con epoxi).",
         "Pega el piso y el techo, y prueba la tapa.",
         "Cola: el estabilizador a escuadra con el ala, la deriva a 90°, y los mandos.",
         "Forra el avión con lámina.", "Pon los servos, el motor y la batería.",
         "Equilibra: apoya el ala en dos dedos en la línea del centro de gravedad. Si cae de morro o de cola, mueve la batería."]
    S = [s for s in S if s]
    return kit.steps(S) if kit is not None else balsa_bi.steps(S, d) if balsa_bi.on(d) else S
