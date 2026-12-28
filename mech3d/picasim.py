"""Taller de aviones RC — exportar un avión a PicaSim 1.9 (contrato: docs/avion/specs/servos_picasim_spec.md §5).

    export(design, kind)  → Package: archivos {ruta: bytes} y `report` (masas, CG, mandos, avisos)
    zip_bytes(pkg)        → ZIP para cualquier PC, con instrucciones para Windows, Linux y Mac
    install(pkg, base)    → copia a la carpeta del usuario, SIN pisar ni borrar nada que no lleve nuestra marca

Formato: docs/AeroplaneXML.md de PicaSim v1.9.1 (y su código, sólo para entender cómo lee cada número). No se copia nada suyo.
Marcos: el nuestro es X hacia la cola, +Y a la derecha, Z arriba, mm; el de PicaSim, x adelante, y izquierda, z arriba, m → (−X, −Y, Z)/1000.

Cómo se traduce el avión:
- Cada ala o cola se reparte en paños rectangulares (Wing) con el área, el centro aerodinámico, la flecha, el diedro, la incidencia y la torsión
  del paño de verdad. Su perfil es un archivo propio con la pendiente de sustentación del taller (aircraft_aero.slope) y el ángulo de
  sustentación nula y el momento por teoría de perfil delgado (aircraft_fw.aero). PicaSim reduce la pendiente con el alargamiento pero no CL0: se compensa.
- La estela de unas alas sobre otras reproduce los mismos factores que el punto neutro del taller; el fuselaje lleva la superficie que
  adelanta el punto neutro lo que dice el taller, y una lateral con el par de guiñada de un cuerpo alargado (DATCOM).
- Masas: estructura estimada (impreso) o planchas de los planos (foamboard) + motor, batería, servos… con el total y el CG del taller.
Es una simulación aproximada: sirve para aprender y comparar, no para certificar nada.
"""
import copy
import io
import json
import math
import os
import re
import unicodedata
import zipfile
from collections import OrderedDict

import numpy as np

from mech3d.aircraft_mio import capacidad, tipo

from mech3d import aircraft as ac
from mech3d import aircraft_aero as aa
from mech3d import aircraft_ctx as cx
from mech3d import aircraft_fw as fw
from mech3d import picasim_model as pm

RHO, G = 1.225, 9.81
A0 = 0.1 * 180 / math.pi                # pendiente (1/rad) que PicaSim supone al corregir por alargamiento
MARK = "MECH3D.json"                    # archivo marca: sólo se reemplaza una carpeta que lo tenga
MARK_XML = "Hecho con Mech3D"           # la misma marca, dentro del archivo de ajustes
KINDS = ("print3d", "foamboard")
APP = "mech3d-picasim"
TRAVEL = {"ail": 22.0, "ele": 20.0, "rud": 25.0, "flap": 35.0, "spoiler": 45.0}      # si no hay radio (= radio_links.TRAVEL)
DIFF, MIX_CAP = 0.3, 1.4
CH = {"ail": 0, "ele": 1, "rud": 2, "thr": 3, "flap": 6, "spoiler": 6}
VISC = 1.5e-5


class PicaError(ValueError):
    """Error con texto en español para la página."""


# ----------------------------------------------------------------------------------------------------------- utilidades
def safe_name(name):
    """Nombre de carpeta: sólo A–Z a–z 0–9 _ -, sin acentos, de 1 a 40 caracteres."""
    s = unicodedata.normalize("NFKD", str(name or "")).encode("ascii", "ignore").decode()
    s = re.sub(r"[^A-Za-z0-9\-]+", "_", s).strip("_-")[:40].strip("_-")
    return s or "avion"


def title_of(name):
    """Texto visible en el menú: una línea, sin caracteres de control."""
    s = "".join(c if c.isprintable() else " " for c in str(name or ""))
    return re.sub(r"\s+", " ", s).strip()[:60] or "Mi avión"


def _esc(s):
    s = "".join(c for c in str(s) if c in "\t\n" or ord(c) >= 32)
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;").replace("\n", " ")


def _n(v):
    if isinstance(v, bool):
        return "1" if v else "0"
    if isinstance(v, (int, np.integer)):
        return str(int(v))
    if isinstance(v, (float, np.floating)):
        if not math.isfinite(v):
            raise PicaError("Un número del avión no es válido: revisa las medidas.")
        s = f"{v:.6f}".rstrip("0").rstrip(".")
        return "0" if s in ("-0", "") else s
    return str(v)


class El(OrderedDict):
    """Elemento XML: atributos ordenados. vec('position', p) escribe positionX/Y/Z."""

    def vec(self, k, p):
        for a, v in zip("XYZ", p):
            self[k + a] = float(v)
        return self

    def get3(self, k, d=0.0):
        return np.array([float(self.get(k + a, d)) for a in "XYZ"])


def _xml(tag, e, ind="    "):
    return f"{ind}<{tag}\n" + "".join(f'{ind}  {k}="{_esc(_n(v))}"\n' for k, v in e.items()) + f"{ind}/>\n"


def P3(p):
    """Punto nuestro (mm) → PicaSim (m)."""
    return np.array([-p[0], -p[1], p[2]], float) / 1000.0


def rotvec(R):
    """Matriz (columnas = ejes) → giro eje·ángulo en grados."""
    c = max(-1.0, min(1.0, (np.trace(R) - 1) / 2))
    a = math.acos(c)
    if a < 1e-9:
        return np.zeros(3)
    if math.pi - a < 1e-6:
        B = (R + np.eye(3)) / 2
        k = int(np.argmax(np.diag(B)))
        v = B[:, k] / math.sqrt(B[k, k])
    else:
        v = np.array([R[2, 1] - R[1, 2], R[0, 2] - R[2, 0], R[1, 0] - R[0, 1]]) / (2 * math.sin(a))
    return np.degrees(a) * v / np.linalg.norm(v)


def rotmat(v):
    a = math.radians(float(np.linalg.norm(v)))
    if a < 1e-12:
        return np.eye(3)
    k = np.asarray(v, float) / np.linalg.norm(v)
    K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + math.sin(a) * K + (1 - math.cos(a)) * K @ K


# ----------------------------------------------------------------------------------------------------------- perfiles y sustentación (fórmulas de PicaSim)
def lift_scale(AR):
    return 1 / (1 + A0 / (math.pi * AR))


def side_ar(AR, lam):
    """Alargamiento que PicaSim usa cuando el aire llega girado `lam` rad al paño (AerofoilDefinition: flujo lateral)."""
    return (AR * math.cos(lam) + math.sin(lam)) ** 2 / AR


def inv_side_ar(AR, lam):
    """Alargamiento que hay que escribir para que, con el paño girado `lam`, PicaSim acabe usando AR."""
    c, s = math.cos(lam), math.sin(lam)
    b = 2 * s * c - AR
    q = b * b - 4 * c * c * s * s
    return max((-b + math.sqrt(max(q, 0))) / (2 * c * c), 0.2) if c > .2 else AR


class Foil:
    """Perfil de PicaSim: los números del archivo y las curvas que saca de ellos."""

    def __init__(self, a, alpha0, cm0, clmax, clmin, cd0, AR, label="", body=False):
        """a = pendiente 3D (1/rad) que tiene que dar en un ala de alargamiento AR; alpha0 en grados."""
        k = lift_scale(AR)
        self.ks = min(max(k, .3), 1.0)
        self.kc = k / self.ks
        self.p = El(name=label)
        cla = a * math.pi / 180 / k
        self.p.update(CLPerDeg=cla, CL0=-alpha0 * cla * self.ks, CM0=cm0, CMPerDeg=0.0, CDFlying=cd0, refRe=200000.0, CDPower=-0.15, minReFrac=0.1,
                      liftPositionOffsetFractionForwards=0.5, liftPositionOffsetFractionReverse=-0.5, dragBucketFactor=0.04, useData=0)
        if body:                                                # cuerpo: no «entra en pérdida»; a partir de 20° se comporta poco a poco como una placa
            self.p.update(dragBucketFactor=0.0, positiveAttachedAngle=20 * self.ks, positiveStallRange=15.0, negativeAttachedAngle=-20 * self.ks, negativeStallRange=-15.0,
                          dragBucketLowerAngle=-15 * self.ks, dragBucketUpperAngle=15 * self.ks)
            return
        self.p["positiveAttachedAngle"], self.p["positiveStallRange"] = self._stall(clmax, AR, 1)
        self.p["negativeAttachedAngle"], self.p["negativeStallRange"] = self._stall(clmin, AR, -1)
        m, w = (self.p["positiveAttachedAngle"] + self.p["negativeAttachedAngle"]) / 2, (self.p["positiveAttachedAngle"] - self.p["negativeAttachedAngle"]) / 2
        self.p["dragBucketLowerAngle"], self.p["dragBucketUpperAngle"] = m - .55 * w, m + .55 * w

    def _stall(self, target, AR, sg):
        """Ángulo (de la curva del perfil) donde empieza la pérdida, para que el máximo de CL en el ala sea `target`."""
        rng = 9.0
        c45 = 1.1 / (1 + 1 / AR)

        def peak(at):
            q = np.linspace(0, 40, 400)
            s = sg * q                                          # ángulo de la curva del perfil
            f = np.where(q <= at, 1.0, np.where(q >= at + rng, 0.0, .5 + .5 * np.cos(np.clip((q - at) / rng, 0, 1) * np.pi)))
            cl = f * (self.p["CL0"] + self.p["CLPerDeg"] * s) * self.kc + (1 - f) * c45 * np.sin(2 * np.radians(s / self.ks))
            return float((sg * cl).max())
        lo, hi = 1.0, 24.0
        for _ in range(40):
            m = (lo + hi) / 2
            lo, hi = (m, hi) if peak(m) < sg * target else (lo, m)
        return sg * round((lo + hi) / 2, 3), sg * rng


def flap_effect(E):
    """Mando de cuerda E (0…1), teoría de perfil delgado: (tau = dα/dδ, dCm c/4 por rad)."""
    th = math.acos(1 - 2 * (1 - E))                             # bisagra: x/c = (1 − cos θ)/2
    return 1 - (th - math.sin(th)) / math.pi, -0.5 * math.sin(th) * (1 - math.cos(th))


ETA_FLAP = 0.80                         # el aire no sigue del todo al mando (ranura, Reynolds bajo)


# ----------------------------------------------------------------------------------------------------------- equipo (= sizing3.js electronics3)
MAH = (300, 450, 650, 800, 1000, 1300, 1500, 1800, 2200, 2700, 3300, 4000, 5000, 6000)
ESC_A = (6, 10, 12, 20, 30, 40, 50, 60, 80, 100, 120)
EDFS = ((40, 330, 170, 3, 38), (50, 700, 420, 4, 62), (64, 1300, 800, 4, 112), (70, 1900, 1250, 4, 150), (80, 2900, 1900, 6, 235), (90, 4000, 2700, 6, 330))
SERVO_G = {"5g": 5.5, "9g": 9.5, "mg90": 13.4}
_types = {}


def type_row(raw):
    """Fila de data/types.json del tipo de avión elegido en la galería ({} si no se sabe)."""
    if not _types:
        try:
            with open(os.path.join(ac.ROOT, "app", "static", "plane", "data", "types.json"), encoding="utf-8") as f:
                t = json.load(f)
            _types.update({q["id"]: q for q in (t["types"] if isinstance(t, dict) else t)})
        except (OSError, ValueError, KeyError):
            pass
    a = raw.get("assist") if isinstance(raw.get("assist"), dict) else {}
    return tipo(_types.get(str(a.get("type"))), a) or {}


def electronics(T, d, eng, n_servo):
    """Motor, batería, variador… orientativos para el peso del avión (las mismas cuentas que «Datos de vuelo»)."""
    M, b, nm = d["mass"]["target_g"], d["wing"]["span"], len(eng)
    nb = 2 if ac._twin().y(d) else 1                            # dos cuerpos: un motor y una batería en cada uno
    edf = bool(eng) and eng[0]["kind"] == "edf"
    kg = max(.05, M / 1000)
    P, cells, F, thr, mins = 0.0, 2, None, T.get("thr") or .45, T.get("minutes") or 8
    if edf:
        F = min(EDFS, key=lambda e: abs(e[0] - eng[0]["D"]))
        P, cells, thr, mins = F[2] * nm, F[3], (T.get("thr") if T.get("prop") == 0 else None) or .62, mins if T.get("prop") == 0 else 4
    elif nm:
        P = kg * (T.get("wkg") or 160)
        cells = 2 if P / nb < 90 else 3 if P / nb < 450 else 4
    V = 3.7 * cells
    need = (P * thr * (mins / 60) / V / .8 * 1000 if P else 500 + .8 * M) / nb
    mAh = capacidad(T, MAH, need, cells, M, nb, b)
    wide = 1.35 if cells > 4 else 1
    bw, bh = 30 + .002 * mAh * wide, 6.5 * min(cells, 4) * wide + .0015 * mAh
    ln = min(max(3800 * mAh * V / 1000 / (bw * bh), 40), 200)
    Pm = P / nm if nm else 0
    amps = next((a for a in ESC_A if a >= Pm / (V * .9) * 1.3), 120) if nm else 0
    D = eng[0]["D"] if nm else 0
    return {"P": P, "Pm": Pm, "cells": cells, "mAh": mAh, "nb": nb, "batt_g": (.028 * mAh * cells + 6) * nb, "batt": (ln, bw, bh), "motor_g": F[4] if F else 10 + .23 * Pm if nm else 0,
            "prop_g": .00025 * D * D + 2 if nm and not edf else 0, "esc_g": 4 + .7 * amps if nm else 0, "rx_g": 8.0, "wires_g": .03 * M + (10 * nm if nm > 1 else 0),
            "servo_g": SERVO_G["5g" if M <= 450 else "9g" if M <= 2200 else "mg90"] + 2, "edf_T": F[1] / 1000 * G if F else 0, "edf": edf, "nm": nm, "n_servo": n_servo}


# ----------------------------------------------------------------------------------------------------------- mandos y radio
def _radio(d, raw, kind, ctr, surfs, notes):
    """Recorridos por mando y lado: {(nombre, 'R'|'L'|'C'): {'ch': {canal: grados PicaSim}, 'diff', 'max', 'rate' (°/s)}}, expo y servos.
    Grados PicaSim: > 0 = borde de fuga abajo (en las derivas, hacia la izquierda; en un spoiler, abierto)."""
    out, expo, servos = {}, {}, None
    res, rd = None, raw.get("radio") if isinstance(raw.get("radio"), dict) else None
    if rd and rd.get("on", True):
        try:
            from mech3d import radio_links as rl
            dd = d if isinstance(d.get("radio"), dict) else rl.attach({"radio": rd}, copy.deepcopy(d))
            if kind == "foamboard":                             # con el grosor y el método de ala del diseño, como sus planos
                dd = dict(dd, _foam=rl.foam_of(raw, dd))
            res = rl.check(dd, kind)
        except Exception as e:                                  # sin radio utilizable: valores por defecto, y se dice
            notes.append(f"No se pudieron leer los servos del diseño ({type(e).__name__}): se usan recorridos normales.")
            res = None
    diff = DIFF
    if res:
        diff = float(res["radio"].get("diff", DIFF))
        ex = res["radio"].get("expo") or {}
        expo = {k: float(ex.get(k) or 0) for k in ("ail", "ele", "rud")}
        by = {c["id"]: c for c in res["controls"]}
        sv = {s["id"]: s for s in res["servos"]}
        lk = {l["control"]: l for l in res["links"] if l.get("ok")}
        one = lambda st: rl.simulate(dict(res, servos=[dict(s, reverse=lk_dir(s, lk, by)) for s in res["servos"]]), st)["controls"]
        full = {k: one({k: 1.0}) for k in ("ail", "ele", "rud", "flap", "spoiler")}
        if any(w.get("code") == "reversed" for w in res.get("warnings", [])):
            notes.append("En tu radio hay un servo que gira al revés. En PicaSim se mueve bien: corrígelo en «Servos y mandos» antes de volar el de verdad.")
        servos = [m for m in res.get("masses", []) if m.get("g")]
    for c in ctr:
        s = surfs[c["surf"]]
        for sd in ("R", "L") if s.sides == 2 else ("C",):
            q, rate = {}, 60 / .12
            r = None
            if res:
                cid = c.get("cid") or {"aileron": "ailerons", "elevon": "elevons", "elevator": "elevator", "rudder": "rudder"}.get(c["type"], c["type"])
                r = by.get(f"{c['surf']}.{cid}.{sd}") or next((x for x in res["controls"] if x["surface"] == c["surf"] and x["side"] == sd and x["type"].startswith(c["type"][:4])), None)
            if r is not None:
                mix, rg = dict(r["mix"]), r["range"]
                f = r.get("follows")
                src = f["id"] if f else r["id"]
                l = lk.get(src)
                if l is not None:
                    for k in mix:                               # lo que de verdad se mueve, con sus topes
                        v = full[k].get(r["id"], mix[k])
                        dn = k == "ail" and v < 0
                        mix[k] = v / (1 - diff) if dn and diff < .95 else v
                    ty = sv[l["servo"]]["type"]
                    m = max(abs(rg[0]), abs(rg[1]))
                    rate = 60 / rl.servo_type(ty)["speed"] * m / max(abs(l.get("th_up") or 42), abs(l.get("th_dn") or 42), 5)
                else:
                    notes.append(f"{r.get('name') or c['name']}: no tiene un servo que lo mueva; en PicaSim lleva el recorrido previsto.")
                mx = max(abs(rg[0]), abs(rg[1]))
            else:
                mix = _mix(c, s, sd, surfs)
                mx = max(abs(v) for v in mix.values()) * (MIX_CAP if len(mix) > 1 else 1)
            for k, v in mix.items():                            # δ del taller (> 0 arriba o derecha) → PicaSim (> 0 abajo o izquierda)
                if c["type"] == "spoiler":
                    q["spoiler"] = abs(v)
                elif k == "ele":
                    q["ele"] = v                                # y además PicaSim cuenta + con la palanca adelante: dos cambios de signo
                else:
                    q[k] = -v
            out[(c["name"], sd)] = {"mix": q, "diff": diff, "max": mx, "rate": rate}
    return out, expo, servos, res


def lk_dir(s, lk, by):
    """«reverse» correcto para un servo: así cada mando va al lado bueno aunque el usuario lo tenga al revés."""
    l = next((x for x in lk.values() if x["servo"] == s["id"]), None)
    return bool(s.get("reverse")) if l is None else l["dir"] < 0


def _mix(c, s, sd, surfs):
    """Recorridos por defecto en grados del taller (> 0 = borde de fuga arriba / derecha) por palanca (+ derecha, + atrás)."""
    T, sg, t = TRAVEL, -1.0 if sd == "L" else 1.0, c["type"]
    if t == "aileron":
        return {"ail": sg * T["ail"]}
    if t == "flaperon":
        return {"ail": sg * T["ail"], "flap": -.5 * T["flap"]}
    if t == "flap":
        return {"flap": -T["flap"]}
    if t == "spoiler":
        return {"spoiler": T["spoiler"]}
    if t == "elevon":
        return {"ail": sg * T["ail"], "ele": T["ele"]}
    if t == "rudder":
        return {"rud": T["rud"]}
    if s.kind == "htail" and s.roll:                            # cola en V: hacia la derecha empuja el lado cuya cara de arriba mira a la derecha
        ny = -math.sin(math.radians(s.roll)) * sg
        return {"ele": T["ele"], "rud": math.copysign(T["rud"], ny)}
    return {"ele": -T["ele"] if s.role == "canard" else T["ele"]}


# ----------------------------------------------------------------------------------------------------------- masas
class Masses:
    """Lista de cajas con masa: [{'name', 'g', 'c' (centro mm), 'e' (tamaño mm), 'tag'}]. tag 'surf:<ala>' = se reparte en sus paños."""

    def __init__(self, ty=0.0):
        self.L, self.ty = [], ty                               # ty: dos cuerpos; lo que va en el centro de uno (Y = 0) se pone en los dos, con sus g cada uno

    def add(self, name, g, c, e, tag="box", both=False, one=False):
        if g <= 0:
            return
        if self.ty and not both and not one and not tag.startswith("surf:") and abs(c[1]) < 1:
            c, both = (c[0], c[1] + self.ty, c[2]), True
        c, e = np.asarray(c, float), np.maximum(np.asarray(e, float), 2.0)
        for sg in ((1, -1) if both else (1,)):
            self.L.append({"name": name + (("_R" if sg > 0 else "_L") if both else ""), "g": float(g), "c": c * (1, sg, 1), "e": e, "tag": tag})

    def total(self, tags=None):
        return sum(m["g"] for m in self.L if tags is None or m["tag"].split(":")[0] in tags)


def surf_mass(s, sp, rho, n_cuts):
    """Gramos de una superficie impresa, los dos lados (= sizing3.js surfMass)."""
    N = s.nodes if getattr(s, "k", None) is None else [(0, s.cr), (s.k[0], s.k[1]), (s.L, s.ct)]
    A = sum((q[0] - p[0]) * (p[1] + q[1]) / 2 for p, q in zip(N[:-1], N[1:]))
    c2 = sum((q[0] - p[0]) * (p[1] ** 2 + p[1] * q[1] + q[1] ** 2) / 3 for p, q in zip(N[:-1], N[1:]))
    xs, zu, zl = s.af(.3)
    tc, st, L, n = float((zu - zl).max()), sp["structure"], s.L, s.sides
    vol = .68 * tc * c2
    if st["mode"] == "solid":
        sh = min(vol, 2.04 * A * .8)
        return n * (sh + .15 * max(0, vol - sh)) * rho * 1.05
    spars = sum(math.pi * (q["d"] + 2.4) * 1.2 * L * q.get("end", 1.0) for q in sp.get("spars") or [])
    kv = 0 if s.vert else .26 * tc * s.cr ** 2 * 24
    ks = min(kv, .8 * (25 * s.cr + .52 * tc * s.cr ** 2))
    ribs = int(L / max(10, st.get("rib_spacing") or 70)) + 2 * n_cuts + 2
    return (1.7 * (ks + .15 * (kv - ks)) + n * (2.04 * A * st["wall"] + ribs * .68 * tc * c2 / L * (st.get("rib_t") or .8) * .75 + spars) * 1.08) * rho


def tube_g(D):
    """g/mm de un tubo (o varilla hasta 4 mm) de carbono."""
    return .0010 * D * D if D <= 4 else .00155 * math.pi / 4 * (D * D - (D - 2) ** 2)


def printed_masses(d, F, surfs, MS):
    from mech3d import aircraft_body as B
    rho = ac.DENSITY[d["print"]["material"]] / 1000
    v3, isfw = ac.is_v3(d), fw.is_fw(d)
    for k, s in surfs.items():
        g = surf_mass(s, d[k], rho, len(d["cuts"].get(k) or []))
        g += sum(s.L * 2 * q.get("end", 1.0) * tube_g(q["d"]) for q in (d[k].get("spars") or []) if not s.vert)
        MS.add(k, g, (0, 0, 0), (1, 1, 1), "surf:" + k)
    if isfw:
        W, P = d["winglets"], d["pod"]
        if W["on"]:
            R = pm.winglet_rings(d, surfs["wing"])
            A = W["height"] * (W["root_chord"] + W["tip_chord"]) / 2
            m = (R[1][1] + R[2][1]) / 2 + (.5 * (W["root_chord"] + W["tip_chord"]) / 2, 0, 0)
            MS.add("Deriva", A * 2.04 * .8 * rho * 1.25, m, ((W["root_chord"] + W["tip_chord"]) / 2, 5, W["height"]), both=True)
        if P["on"]:
            zb = fw.pod_zb(d)
            MS.add("Capsula", (P["width"] + 1.6 * P["height"]) * P["length"] * .8 * P["wall"] * rho, (P["x"] + P["length"] / 2, 0, zb + P["height"] / 2),
                   (P["length"], P["width"], P["height"]), "fus")
        if d["motor"]["mount"] == "pusher":
            w = d["wing"]
            MS.add("Bancada", 4800 * rho, (w["x"] + d["motor"]["x_frac"] * w["root_chord"], 0, w["z"]), (4, 40, 40))
    if F is not None:
        f, n = d["fuselage"], 9
        X = np.linspace(0, F.Ln, n + 1)
        flat = getattr(F, "kind", "") == "profile"
        for a, b in zip(X[:-1], X[1:]):
            m = (a + b) / 2
            R = pm.body_ring(F, m)
            per = float(np.linalg.norm(R - np.roll(R, -1, 0), axis=1).sum())
            zt, zb = pm.body_z(F, m)
            hw = F.ab(m)[0]
            if flat:
                vol = (b - a) * 2 * hw * (zt - zb) * .82
                sh = min(vol, per * (b - a) * .8)
                g = (sh + .15 * (vol - sh)) * rho * 1.12
            else:
                g = per * (b - a) * f["wall"] * rho * 1.22      # piel + mamparos de las juntas
            MS.add(f"Fuselaje{len(MS.L)}", g, (m, 0, (zt + zb) / 2), (b - a, 2 * hw, zt - zb), "fus")
        if f["firewall"]["on"]:
            MS.add("Cortafuegos", 2600 * rho, (2, 0, F.zc(0)), (4, 30, 30))
    if not v3 or F is None:
        return
    c = d["fuselage"].get("canopy") or {}
    if c.get("on") and c["kind"] not in ("cabin", "airliner"):
        x = c["x0"] + c["len"] / 2
        MS.add("Cabina", c["len"] * (c["w"] * 1.15 + c["h"] * 2.2 + 12) * rho, (x, 0, F.top(min(x, F.Ln))), (c["len"], c["w"], max(c["h"], 8)))
    c = d["fuselage"].get("cowl") or {}
    if c.get("kind", "none") != "none":
        a, h = F.ab(0.0)
        MS.add("Carenado", math.pi * (a + h) * c["len"] * 1.4 * rho, (-c["len"] / 2, 0, F.zc(0)), (c["len"], 2 * a, 2 * h))
    for n in B.nacelles(d, F, surfs):
        g = math.pi * n["D"] * n["N"] * (2.1 if n["kind"] == "edf" else .98) * 1.2 * rho
        MS.add("Gondola" + str(n["i"]), g, (n["x"] + n["N"] / 2, n["y"], n["z"]), (n["N"], n["D"], n["D"]), both=n["sides"] == 2)
        if n["kind"] == "pylon":
            MS.add("Pilon", (n["z"] - n["zb"]) * n["N"] * 1.4 * rho, (n["xs"], 0, (n["z"] + n["zb"]) / 2), (n["cp"], n["tp"], n["z"] - n["zb"]))
    g = B.edf_data(d, F)
    if g:
        MS.add("Tomas y escape", (4 * (g["Xj"] - g["Xi"]) * (g["hi"] + 2 * g["wi"]) + 2 * math.pi * g["r_t"] * (F.Ln - g["x"] - g["len"]) * .75) * .9 * rho,
               ((g["Xi"] + F.Ln) / 2, 0, g["z"]), (F.Ln - g["Xi"], g["D"], g["D"]))
    _hardware_masses(d, F, surfs, MS, rho, B)
    fl = B.gear_layout(d, F, surfs)
    if fl and fl["kind"] == "floats":
        q = fl["float"]
        MS.add("Flotador", math.pi * (q["w"] + q["h"]) / 2 * .62 * q["L"] * 1.0 * rho * 1.2, (q["x"] + .46 * q["L"], q["y"], q["zm"]), (q["L"], q["w"], q["h"]), both=True)
    sp = B.amphi.data(d, F)
    if sp:
        MS.add("Aleta_flotante", B.amphi.volume(sp) * rho, (sp["x0"] + .5 * sp["c0"], (sp["y0"] + sp["y1"]) / 2, sp["z0"]), (sp["c0"], sp["y1"] - sp["y0"], sp["th"]), both=True)
    if fl and fl.get("tip"):
        q = fl["tip"]
        MS.add("Flotador_punta", math.pi * (q["w"] + q["h"]) / 2 * .62 * q["L"] * rho * 1.2, (q["x"] + .46 * q["L"], q["y"], q["zm"]), (q["L"], q["w"], q["h"]), both=True)


def _hardware_masses(d, F, surfs, MS, rho, B, struts=True):
    """Tubos, alambre, ruedas y montantes de un avión v3."""
    b = B.boom_data(d, F, surfs)
    if b:
        ln = b["x1"] - b["x0"]
        MS.add("Tubo_cola", ln * tube_g(b["d"]) + 90 * (b["d"] + 20) * 3 * rho, ((b["x0"] + b["x1"]) / 2, b["y"], b["z"]), (ln, b["d"], b["d"]), both=b["sides"] == 2)
    g = B.gear_layout(d, F, surfs)
    if g:
        for w in g["wheels"]:
            both, ty = w["id"] == "wheel_R" or bool(MS.ty), (0, MS.ty, 0)      # (dos cuerpos: una rueda debajo de cada uno)
            vol = math.pi * w["D"] ** 2 / 4 * w["w"] * .62
            sh = min(vol, math.pi * w["D"] ** 2 * .64)
            m = (sh + .15 * (vol - sh)) * rho + (w["D"] ** 2 * 4.2 * rho if d["gear"].get("spats") and both else 0)
            MS.add("Rueda" if both else "Rueda_morro", m, np.add((w["x"], w["y"], w["z"]), ty), (w["D"], w["w"], w["D"]), both=both)
            Q = np.array(w["leg"], float)
            ln = float(np.linalg.norm(np.diff(Q, axis=0), axis=1).sum())
            lo, hi = Q.min(0), Q.max(0)
            MS.add("Alambre" if both else "Alambre_morro", ln * .0062 * d["gear"]["wire_d"] ** 2, (lo + hi) / 2 + ty, hi - lo, both=both)
    if struts:
        st = d.get("struts") or {}
        for m in B.strut_data(d, F, surfs):
            if m["kind"] == "wing":
                p, q = np.array(m["bot"]), np.array(m["top"])
            else:
                f = B._strut_feet(d, F, m)
                p, q = np.array([f["lo"][0][0], m["y"], f["lo"][0][1]]), np.array([f["hi"][-1][0], m["y"], f["hi"][-1][1]])
            ln = float(np.linalg.norm(q - p)) * (1 if m["kind"] == "wing" else 2.6)
            MS.add("Montante", ln * st["chord"] * st["t"] * .62 * rho, (p + q) / 2, np.abs(q - p) + 6, both=True)


def foam_masses(d, raw, foam, parts, F, surfs, MS, W=None):
    """Masas de las planchas de los planos: cada pieza con su área, puesta en su sitio. parts = piezas con `sols` (v3) o None (ala volante)."""
    from mech3d import foamboard as fb, aircraft_body as B
    dens = fb.areal_density(foam) / 1e4                         # g/mm²
    glue = 1.12                                                 # cola y cinta: +12 % (lo normal en los planos)
    if fw.is_fw(d):
        ctx = fb._ctx()
        wc = fb.WingCtx(d, foam)
        if W and W["wing"].tech:                                # técnica nueva: ya está hecha (sin el papel ni la espuma que se quitan)
            wc = W["wing"]
            ps = list(wc.pieces)
        else:
            ps, _ = fb.wing_parts(wc, ctx)
        less = lambda p: p.__dict__.get("less_g", 0.0) * p.qty * glue
        ps = ps + fb.fw_parts(d, wc, foam, ctx)
        g = {"wing": W["wing"].rod_g} if W and W["wing"].tech else {}
        for p in ps:
            if p.foam:
                k = "fin" if p.id.startswith(("winglet", "fin")) or "eriva" in p.name else "pod" if p.id.startswith(("pod", "bay", "box", "motor", "power")) else "wing"
                g[k] = g.get(k, 0) + p.area() * p.qty * dens * glue - less(p)
        MS.add("wing", g.get("wing", 0), (0, 0, 0), (1, 1, 1), "surf:wing")
        N, P = d["winglets"], d["pod"]
        if N["on"]:
            R = pm.winglet_rings(d, surfs["wing"])
            m = (R[1][1] + R[2][1]) / 2 + (.25 * (N["root_chord"] + N["tip_chord"]), 0, 0)
            MS.add("Deriva", g.get("fin", 0) / 2, m, ((N["root_chord"] + N["tip_chord"]) / 2, foam["thickness"], N["height"]), both=True)
        MS.add("Capsula", g.get("pod", 0), (P["x"] + P["length"] / 2, 0, fw.pod_zb(d) + P["height"] / 2), (P["length"], P["width"], P["height"]), "fus")
        return
    wood = .0045                                                # madera / contrachapado de las piezas que no son espuma (g/mm² con 3 mm)
    for p in parts:
        if p.group == "template":
            continue
        g = p.area() * p.qty * (dens * glue if p.foam else wood * .5) - p.__dict__.get("less_g", 0.0) * p.qty * glue      # (less_g: papel y espuma que se quitan en las alas nuevas)
        k = next((q for q in ("wing2", "wing3") if p.id.startswith(q)), None) or getattr(p, "wing", None)
        if k is None and p.group in ("htail", "vtail") and p.group in surfs:
            k = p.group
        if k in surfs:
            MS.add(p.id, g, (0, 0, 0), (1, 1, 1), "surf:" + k)
            continue
        S = p.__dict__.get("sols", [])
        if not S:
            continue
        A = [q.mesh()[0] for q in S]
        w = [np.ptp(v, 0) for v in A]
        ar = [max(sorted(q)[1] * sorted(q)[2], 1.0) for q in w]
        tot = sum(a * (2 if q.both else 1) for a, q in zip(ar, S))
        for v, q, a in zip(A, S, ar):
            lo, hi = v.min(0), v.max(0)
            MS.add(p.id, g * a / tot, (lo + hi) / 2, hi - lo, "fus" if p.group in ("fuselage", "hatch", "former") else "box", both=q.both, one=True)
    for k, wc in (W or {}).items():
        if wc.tech and k in surfs:
            MS.add("Varillas_" + k, wc.rod_g, (0, 0, 0), (1, 1, 1), "surf:" + k)
    if ac.is_v3(d):
        _hardware_masses(d, F, surfs, MS, ac.DENSITY["pla"] / 1000, B, struts=False)


def equipment(d, E, eng, F, surfs, ctr, servos, MS):
    """Motor, variador, servos, receptor y cables en su sitio. La batería se coloca después, para dejar el CG donde dice el taller."""
    isfw, ms = fw.is_fw(d), d["mass"]
    if isfw:
        E.update(batt_g=ms["battery_g"], servo_g=ms["servo_g"], rx_g=ms["rx_esc_g"], esc_g=0, wires_g=0, motor_g=ms["motor_g"], prop_g=0,
                 batt=(ms["battery_len"], E["batt"][1], E["batt"][2]))
    for e in eng:
        L = e["len"]
        if e["kind"] == "prop":
            MS.add(e["name"], E["motor_g"], (e["x"] + e["dir"] * L / 2, e["y"], e["z"]), (L, 28, 28), "eq")
            MS.add("Helice_" + e["name"], E["prop_g"], (e["xp"], e["y"], e["z"]), (6, .7 * e["D"], .7 * e["D"]), "eq")
        else:
            MS.add(e["name"], E["motor_g"], (e["x"], e["y"], e["z"]), (L, e["D"], e["D"]), "eq")
    if isfw:
        P, w = d["pod"], d["wing"]
        px, pz = (P["x"] + P["length"] / 2, fw.pod_zb(d) + P["height"] / 2) if P["on"] else (w["x"] + .4 * w["root_chord"], w["z"])
        MS.add("Receptor y variador", E["rx_g"], (px, 0, pz), (40, 25, 12), "eq")
    else:
        fx = lambda x: (x, 0, (sum(pm.body_z(F, min(max(x, 1), F.Ln - 1))) / 2 if F is not None else d["wing"]["z"]))
        ty = MS.ty
        x0 = eng[0]["x"] if eng and (ty or abs(eng[0]["y"]) < 1) and F is not None else d["wing"]["x"]
        for e in eng[:1] if ty else eng:                        # (dos cuerpos: lo de uno sale en los dos)
            if abs(e["y"]) > 1 and not ty:
                MS.add("Variador", E["esc_g"], (e["x"] + 45, e["y"], e["z"]), (45, 25, 10), "eq")
            else:
                MS.add("Variador", E["esc_g"], fx(min(max(x0 - e["dir"] * 55, 30), (F.Ln if F else 1e4) - 30)), (45, 25, 10), "eq")
        MS.add("Cables", E["wires_g"] / 2 if ty else 0, fx(d["wing"]["x"] + .3 * d["wing"]["root_chord"]), (60, 20, 10), "eq")      # (dos cuerpos: la mitad en cada uno)
        MS.add("Receptor", E["rx_g"] + (0 if ty else E["wires_g"]), np.add(fx(d["wing"]["x"] + .5 * d["wing"]["root_chord"]), (0, ty, 0)), (45, 25, 12), "eq")      # (dos cuerpos: en el derecho)
    if servos:
        for m in servos:
            if not re.search(r"bater|variador|esc|recept|rx", str(m.get("id", "")) + str(m.get("what", "")), re.I):
                MS.add("Servo_" + safe_name(m["id"]), m["g"], (m["x"], m["y"], m["z"]), (23, 12, 24), "eq", one=True)
        return
    for c in ctr:                                               # sin radio: junto a su mando en el ala; los de la cola, en el fuselaje
        s = surfs[c["surf"]]
        y = (c["sa"] + c["sb"]) / 2
        if c["surf"] in ac.WING_KINDS and s.role != "canard" or F is None:
            p = s.wpoint(y / s.L, max(pm.hinge_frac(s, c, y) - .12, .2))
            MS.add("Servo_" + c["name"], E["servo_g"], p, (12, 23, 12), "eq", both=s.sides == 2)
        else:
            x = min(d["wing"]["x"] + d["wing"]["root_chord"] + 30, .75 * F.Ln) if s.role != "canard" else min(s.x0 + s.cr + 30, .5 * F.Ln)
            two = s.sides == 2 and bool(s.roll or s.vert)
            if MS.ty:                                           # dos cuerpos: un timón en cada uno; el del elevador, en el izquierdo
                MS.add("Servo_" + c["name"], E["servo_g"], (x, MS.ty * (1 if two else -1), sum(pm.body_z(F, x)) / 2), (23, 12, 24), "eq", both=two)
                continue
            MS.add("Servo_" + c["name"], E["servo_g"] * (2 if two else 1), (x, 0, sum(pm.body_z(F, x)) / 2), (23, 26 if two else 12, 24), "eq")


def battery_range(d, F, E, eng):
    """[adelante, atrás] del centro de la batería y su altura (= sizing3.js battRange)."""
    ln, bw, bh = E["batt"]
    w = d["wing"]
    if fw.is_fw(d):
        P = d["pod"]
        a, b = (P["x"] + .15 * P["length"], P["x"] + .85 * P["length"]) if P["on"] else (w["x"] + .10 * w["root_chord"], w["x"] + .55 * w["root_chord"])
        z = fw.pod_zb(d) + P["height"] / 2 if P["on"] else w["z"]
        return a + ln / 2, max(b - ln / 2, a + ln / 2), lambda x: z
    if F is None:
        return w["x"] - 100, w["x"] + w["root_chord"], lambda x: w["z"]
    lay = (d.get("engines") or {}).get("layout", "nose")
    zz = lambda x: sum(pm.body_z(F, min(max(x, 1), F.Ln - 1))) / 2
    if getattr(F, "kind", "") == "profile":
        return 30 + ln / 2, max(60, .5 * F.Ln), zz
    x0 = 18.0 if lay == "nose" and d["fuselage"]["firewall"]["on"] else 6.0
    wall = d["fuselage"]["wall"]
    for X in np.arange(x0, .6 * F.Ln, 4):
        a, h = F.ab(X)
        if a >= bw / 2 + wall + 2 and 2 * h >= bh + 2 * wall + 3:
            x0 = float(X)
            break
    else:
        x0 = .2 * F.Ln
    x1 = max(x0 + ln + 4, F.Ln - 30 if lay == "pusher" else .72 * F.Ln)
    if lay == "edf":
        x1 = min(x1, min(e["x"] - e["len"] / 2 for e in eng) - 12)
    return x0 + ln / 2, max(x0 + ln / 2 + 1, x1 - ln / 2), zz


def close_masses(MS, d, F, E, eng, target, xcg, surf_x, notes):
    """Ajusta la estructura al peso total y pone la batería (y, si hace falta, lastre) para que el CG caiga en xcg. → dict del reparto."""
    fixed = [m for m in MS.L if m["tag"] == "eq"]
    st = [m for m in MS.L if m["tag"] != "eq"]
    cx_ = lambda m: surf_x[m["tag"][5:]] if m["tag"].startswith("surf:") else m["c"][0]
    Ms, Mf, Mb = sum(m["g"] for m in st), sum(m["g"] for m in fixed), E["batt_g"]
    rest = target - Mf - Mb
    info = {"structure_est_g": round(Ms, 1), "equipment_g": round(Mf, 1), "battery_g": round(Mb, 1), "ballast_g": 0.0, "scaled": 1.0}
    if rest < .35 * Ms:                                         # el equipo típico no cabe en el peso objetivo: se aligera también
        k = max((target - .35 * Ms) / max(Mf + Mb, 1e-6), .3)
        for m in fixed:
            m["g"] *= k
        Mf, Mb = Mf * k, Mb * k
        rest = target - Mf - Mb
        notes.append("El peso objetivo del avión se queda corto para su estructura y su equipo: en PicaSim vuela con el peso objetivo, pero el de verdad pesará más.")
    extra = 0.0
    if rest > Ms * 1.25:                                        # sobra peso: tornillos, pintura, refuerzos…, repartidos como la estructura
        extra = rest - Ms * 1.25
        rest = Ms * 1.25
        if extra > .1 * target:
            notes.append(f"La estructura y el equipo suman unos {target - extra:.0f} g, menos que el peso objetivo ({target:.0f} g). En PicaSim vuela con el peso objetivo; si el tuyo sale más ligero volará más despacio y suave.")
    k = rest / max(Ms, 1e-6)
    for m in st:
        m["g"] *= k
    info["scaled"] = round(k, 3)
    a, b, zz = battery_range(d, F, E, eng)
    nb = 2 if MS.ty else 1                                      # dos cuerpos: media batería, medio lastre… en cada uno
    mom = sum(m["g"] * cx_(m) for m in st + fixed)
    free = Mb + extra
    xb = (target * xcg - mom) / max(free, 1e-6)
    x = min(max(xb, a), b)
    if extra:
        MS.add("Varios", extra / nb, (x, 0, zz(x)), (60, 30, 20), "eq")
    if abs(x - xb) > .01:                                       # ni con la batería en el tope: lastre en el morro (o en la cola), quitado de la estructura
        nose = xb < x
        xl = _nose_x(d, F, eng) if nose else _tail_x(d, F)
        need = target * xcg - mom - free * x
        ms, xs = sum(m["g"] for m in st), sum(m["g"] * cx_(m) for m in st) / sum(m["g"] for m in st)
        g = need / (xl - xs)
        if g > .6 * ms:
            xl = xs + need / (.6 * ms)
            g = .6 * ms
            notes.append("El avión necesita mucho lastre para quedar equilibrado: revisa el equilibrio en el taller (mueve el ala o el equipo).")
        for m in st:
            m["g"] *= 1 - g / ms
        MS.add("Lastre", g / nb, (xl, 0, zz(xl)), (18, 14, 14), "eq")
        info["ballast_g"] = round(g, 1)
        info["ballast_x"] = round(xl, 1)
    MS.add("Bateria", Mb / nb, (x, 0, zz(x)), E["batt"], "eq")
    info["battery_x"] = round(x, 1)
    return info


def _nose_x(d, F, eng):
    if fw.is_fw(d):
        P, w = d["pod"], d["wing"]
        return P["x"] + 10 if P["on"] else w["x"] + 5
    return 12.0 if F is not None else d["wing"]["x"] - 150.0


def _tail_x(d, F):
    if fw.is_fw(d) or F is None:
        w = d["wing"]
        return w["x"] + w["sweep"] + w["tip_chord"] * .8
    return max(F.Ln - 15, d["htail"]["x"] if d["htail"]["on"] else 0)


# ----------------------------------------------------------------------------------------------------------- superficies → Wing
def _span_cuts(s, cs):
    """Estaciones de corte de los paños: nodos de la planta, extremos de los mandos y trozos con poca variación de cuerda."""
    fix = {0.0, float(s.L)} | {float(n[0]) for n in s.nodes}
    if getattr(s, "k", None):
        fix.add(float(s.k[0]))
    ctl = {v for c in cs for v in (c["sa"], c["sb"])}
    ys = sorted(fix | ctl)
    out, tol = [0.0], .035 * s.L
    for y in ys[1:]:                                            # las puntas redondas traen muchos nodos: se juntan los paños muy finos
        if y - out[-1] < tol:
            if y >= s.L - 1e-6:
                if len(out) > 1:
                    out[-1] = s.L
                else:
                    out.append(s.L)
            elif y in ctl and out[-1] not in ctl and len(out) > 1:
                out[-1] = y
            continue
        out.append(y)
    out[-1] = float(s.L)
    fine = [out[0]]
    for a, b in zip(out[:-1], out[1:]):
        ca, cb = s.chord(a / s.L), s.chord(b / s.L)
        n = max(1, int(math.ceil((b - a) / (.36 * s.L))), min(int(math.ceil(abs(ca - cb) / (.30 * max(ca, cb)))), int((b - a) / (.05 * s.L))))
        fine += [a + (b - a) * i / n for i in range(1, n + 1)]
    return fine


def panel(s, a, b, side):
    """Paño [a, b] (mm) del lado side (+1 derecha, −1 izquierda) → dict en marco PicaSim (m)."""
    ys = np.linspace(a, b, 9)
    w = np.array([1, 4, 2, 4, 2, 4, 2, 4, 1.0]) * (b - a) / 24
    c = np.array([s.chord(y / s.L) for y in ys])
    A = float(w @ c)
    mir = np.array([1.0, side, 1.0])

    def pt(y, f):
        """Punto de la cuerda recta BA–BF (sin curvatura: PicaSim mide el ángulo desde la cuerda)."""
        t = y / s.L
        return P3(s.to_world(s.place(t, [[f * s.chord(t), 0.0]]))[0] * mir)
    q = np.array([pt(y, .25) for y in ys])
    ac_ = (w * c) @ q / A                                       # centro aerodinámico: media del 25 % pesada por cuerda
    m0, m1 = pt(a, .5), pt(b, .5)
    ch = (w * c) @ np.array([pt(y, 0.0) - pt(y, 1.0) for y in ys])
    ex0 = ch / np.linalg.norm(ch)
    d = m1 - m0
    if s.vert or side < 0:
        out = d
    else:
        out = -d                                                # derecha: +y del paño apunta igualmente a la izquierda
    ey = out / np.linalg.norm(out)
    ex = ex0 - ey * float(ex0 @ ey)
    ex /= np.linalg.norm(ex)
    ez = np.cross(ex, ey)
    span = float(np.linalg.norm(d))
    area = A / 1e6 * (span * 1000 / (b - a)) * float(np.linalg.norm(np.cross(ex0, ey)))        # cuerda × envergadura desarrollada, proyectada a la cuerda
    chord = area / span
    ctr = ac_ - ex * chord / 4                                  # PicaSim pone la fuerza a 1/4 de cuerda del centro: ahí cae el centro aerodinámico
    return {"R": np.column_stack([ex, ey, ez]), "root": ctr - ey * span / 2, "chord": chord, "span": span, "center": ctr, "ac": ac_, "area": area,
            "a": a, "b": b, "side": side}


def _sweep(R):
    """Giro (rad) con que el aire de frente llega al paño, medido en su propio plano: es la flecha."""
    return math.atan2(abs(R[0, 1]), abs(R[0, 0]))


class Build:
    """Estado de una exportación: elementos XML y sus perfiles."""

    def __init__(self):
        self.wings, self.foils, self.engines, self.jets, self.wheels, self.shapes, self.crash = [], OrderedDict(), [], [], [], [], []
        self.fus, self.cs, self.info = [], [], {}


def _thick(af):
    return float((af["zu"] - af["zl"]).max()), float((0.5 * (af["zu"] + af["zl"])).max() - min(0.0, (0.5 * (af["zu"] + af["zl"])).min()))


def _cl_limits(tc, camber, delta, flat):
    mx = 1.0 if delta else min(max(1.08 + 4.0 * camber - (.12 if tc < .075 else 0), .95), 1.45)
    if flat:
        mx = min(mx, 1.0)
    return mx, -max(min(1.05 - 3.0 * camber, mx), .55)


def _cd0(tc, foam):
    """Resistencia del perfil a Re 200.000: placa mitad laminar mitad turbulenta × factor de forma (más áspero en foamboard)."""
    cf = (.0030 + .0059) / 2
    return 2 * cf * (1 + 2 * tc + 60 * tc ** 4) * (1.25 if foam else 1.05)


def surfaces_to_wings(B, d, surfs, ctr, RT, expo, an, foam, foam_p, W=None):
    """Rellena B.wings / B.foils con todas las superficies y B.owner[(mando, lado)] = nombre del paño que lo mueve.
    W = alas de foamboard ya hechas {superficie: wc}: con técnica nueva cuenta el perfil CONSTRUIDO, no el elegido."""
    from mech3d import foam_wing_use as use
    isfw = fw.is_fw(d)
    rows = {r["kind"]: r for r in an["rows"]} if an else {}
    B.owner, B.groups = {}, {}
    delta = d["wing"].get("shape") == "delta"
    for k, s in surfs.items():
        cs = [c for c in ctr if c["surf"] == k]
        if s.vert:
            H, S = s.L, sum(panel(s, a, b, 1)["area"] for a, b in [(0, s.L)]) * 1e6
            low = d["htail"]["on"] and (d.get("tail") or {}).get("type", "conventional") in ("t", "h")
            AR = H * H / S * (1.9 if low else 1.55)             # el fuselaje o el estabilizador hacen de placa en un extremo
            a3, tan = aa.slope(AR, 0.0) * .95, 0
        elif isfw:
            pf = fw.planform(d["wing"])
            AR, tan = pf["AR"], math.tan(math.radians(pf["phi25"]))
            a3 = aa.slope(AR, tan)
        else:
            r = rows[k]
            AR, a3 = r.get("AR_eff", r["AR"]), r["a"] * r["eta"]
        cuts = _span_cuts(s, cs)
        sides = ((1, "C"),) if s.sides == 1 else ((1, "R"), (-1, "L"))
        wc = (W or {}).get(k)
        wc = wc if wc is not None and wc.tech else None
        flat = foam and (k in ("htail", "vtail") or foam_p["wing_method"] == "flat") and wc is None
        name0 = {"wing": "Ala", "wing2": "Ala2", "wing3": "Ala3", "htail": "Cola", "vtail": "Deriva"}[k]
        span = 2 * abs(s.wpoint(1.0, .4)[1]) / 1000 if not s.vert else 0.0
        a_r, a_t = fw.aero(s.p["airfoil"]), fw.aero(s.p.get("tip_airfoil") or s.p["airfoil"])
        for sg, sd in sides:
            B.groups.setdefault(k, {})[sd] = []
            for i, (a, b) in enumerate(zip(cuts[:-1], cuts[1:])):
                p = panel(s, a, b, sg)
                t = (a + b) / 2 / s.L
                al0, cm0 = (a_r[q] + (a_t[q] - a_r[q]) * t for q in ("alpha0", "cm"))
                xs, zu, zl = s.af(t)
                tc, cam = _thick({"zu": zu, "zl": zl})
                if wc is not None:
                    al0, cm0, tc, cam = use.built_at(wc, (a + b) / 2)
                if flat:
                    al0, cm0, tc, cam = 0.0, 0.0, max(foam_p["thickness"] / 1000 / p["chord"], .02), 0.0
                mx, mn = _cl_limits(tc, cam, delta and k == "wing", flat)
                lam = _sweep(p["R"])
                same = (s.afr is s.aft or flat) and wc is None
                fid = f"Perfil_{name0}" + ("" if same else f"_{i + 1}")
                if fid not in B.foils:
                    B.foils[fid] = Foil(a3, al0, cm0, mx, mn, _cd0(tc, foam), AR, f"{name0} ({s.p['airfoil']})")
                w = El(name=f"{name0}_{sd}{i + 1}" if sd != "C" else f"{name0}_{i + 1}", aerofoil=fid)
                w.vec("position", p["root"]).vec("rotation", rotvec(p["R"]))
                w.update(extentsX=p["chord"], extentsY=p["span"], extentsZ=max(tc * p["chord"], .003), mass=0.0, collide=1 if t > .5 or s.vert or k == "htail" else 0,
                         numSections=2 if p["span"] > .12 and not s.vert else 1, wingAspectRatio=inv_side_ar(AR, lam), wingSpanEfficiency=.85 if k == "wing" else .8)
                if span > .15:
                    w["groundEffectSpan"] = span
                w["_p"] = p
                w["_foil"] = fid
                w["_kind"] = k
                c = next((q for q in cs if q["sa"] - 1 <= (a + b) / 2 <= q["sb"] + 1 and q["type"] != "spoiler"), None)
                sp = next((q for q in cs if q["sa"] - 1 <= (a + b) / 2 <= q["sb"] + 1 and q["type"] == "spoiler"), None)
                c = c or sp
                if c:
                    _control(w, c, s, RT[(c["name"], sd)], expo, a3, (a + b) / 2)
                    B.owner.setdefault((c["name"], sd), w["name"])
                B.wings.append(w)
                B.groups[k][sd].append(w)
    if isfw and d["winglets"]["on"]:
        W = d["winglets"]
        a0, _, a2 = pm.winglet_rings(d, surfs["wing"])
        S = W["height"] * (W["root_chord"] + W["tip_chord"]) / 2
        AR = W["height"] ** 2 / S * 1.9
        B.foils["Perfil_Deriva"] = Foil(aa.slope(AR, 0), 0, 0, 1.0, -1.0, _cd0(.08, foam), AR, "Deriva")
        for sg, sd in ((1, "R"), (-1, "L")):
            m = np.array([1.0, sg, 1.0])
            H = W["height"]
            _, O, _ = pm.winglet_rings(d, surfs["wing"])[1]
            zf = H / 3 * (W["root_chord"] + 2 * W["tip_chord"]) / (W["root_chord"] + W["tip_chord"])
            mac = 2 / 3 * (W["root_chord"] + W["tip_chord"] - W["root_chord"] * W["tip_chord"] / (W["root_chord"] + W["tip_chord"]))
            acp = P3((O + (a2[1] - O) * zf / H + (mac / 4, 0, 0)) * m)
            ey = P3((a2[1] - O) * m * (0, 1, 1))
            ey /= np.linalg.norm(ey)
            ex = np.array([1.0, 0, 0])
            R = np.column_stack([ex, ey, np.cross(ex, ey)])
            ch, sp = S / H / 1000, H / 1000
            ctr = acp - ex * ch / 4
            w = El(name=f"Deriva_{sd}", aerofoil="Perfil_Deriva").vec("position", ctr - ey * sp / 2).vec("rotation", rotvec(R))
            w.update(extentsX=ch, extentsY=sp, extentsZ=.008 if not foam else foam_p["thickness"] / 1000, mass=0.0, collide=1, numSections=1, wingAspectRatio=AR, wingSpanEfficiency=.8)
            w["_p"] = {"center": ctr, "R": R, "chord": ch, "span": sp, "area": ch * sp, "side": sg, "ac": acp}
            w["_foil"], w["_kind"] = "Perfil_Deriva", "winglet"
            B.wings.append(w)


def _control(w, c, s, r, expo, a3, y):
    """Mando de un paño: mezcla de canales, diferencial, expo, velocidad del servo y efecto aerodinámico."""
    if c["type"] == "spoiler":
        w.update(degreesPerControl=r["max"], controlPerChannel6=.5, controlPerAbsChannel6=.5, controlRate=r["rate"] / r["max"], controlClamp=1.0,
                 CLPerDegree=-.45 / 45, CDPerDegree=.0022, flapFraction=0.0)
        return
    E = 1 - pm.hinge_frac(s, c, y)
    tau, cmd = flap_effect(E)
    D = max(r["max"], 1.0)
    w["degreesPerControl"] = D
    for k, v in r["mix"].items():
        n = CH[k]
        q = v / D
        if k == "ail" and r["diff"]:                            # el que baja se mueve menos: (1 − diff)
            w[f"controlDifferentialPerChannel{n}"] = -(r["diff"] / 2) / (1 - r["diff"] / 2)
            q *= 1 - r["diff"] / 2
        e = expo.get(k, 0.0)
        if e:                                                   # expo de la emisora ≈ potencia con el mismo valor a media palanca
            p = math.log(.5 * (1 - e) + .125 * e) / math.log(.5)
            w[f"controlExpPerChannel{n}"] = p
            q = math.copysign(abs(q) ** (1 / p), q)
        if k in ("flap", "spoiler"):                            # el flap sólo baja: media señal normal + media en valor absoluto
            w[f"controlPerChannel{n}"], w[f"controlPerAbsChannel{n}"] = q / 2, abs(q) / 2 * (1 if q > 0 else -1)
        else:
            w[f"controlPerChannel{n}"] = q
    w.update(controlRate=max(r["rate"] / D, .5), controlClamp=1.0, flapFraction=E, CLPerDegree=max(a3 * math.pi / 180 * (tau * ETA_FLAP - E), 0.0),
             CMPerDegree=cmd * ETA_FLAP * math.pi / 180, CDPerDegree=.0756 * E ** 1.38, controlHalfSpeed=100.0)


def add_wash(B, d, an):
    """Estelas: las mismas proporciones que el punto neutro del taller (aircraft_aero.analyse)."""
    if not an:
        return
    rows = {r["kind"]: r for r in an["rows"]}
    typ = (d.get("tail") or {}).get("type", "conventional")

    def give(dst, src, total):
        """Reparte `total` (fracción de dε/dα) entre los dos paños de raíz de cada ala de `src` (como mucho 4 nombres)."""
        S = sum(rows[k]["S"] for k in src)
        L = []
        for k in sorted(src, key=lambda q: -rows[q]["S"])[:2]:
            n = sum(rows[q]["S"] for q in sorted(src, key=lambda q: -rows[q]["S"])[:2])
            for sd in ("R", "L"):
                L.append((_inner(B.groups[k][sd]), total * rows[k]["S"] / n / 2))
        for w in dst:
            for i, (nm, f) in enumerate(L):
                w[f"washFromWingName{i + 1}"], w[f"washFromWingFraction{i + 1}"] = nm, f
    e = lambda k: 2 * rows[k]["a"] / (math.pi * rows[k].get("AR_eff", rows[k]["AR"]))
    main = [r for r in an["rows"] if r["role"] in ("main", "upper", "lower", "middle")]
    mk = [r["kind"] for r in main]
    mean = sum(r["S"] * e(r["kind"]) for r in main) / sum(r["S"] for r in main)
    for r in an["rows"]:
        k = r["kind"]
        dst = [w for L in B.groups.get(k, {}).values() for w in L]
        if r["role"] in ("htail", "tandem"):
            give(dst, mk, (1 - r["k"]) / mean)
        elif an["canard"] and r["role"] != "canard":
            c = an["canard"]["kind"]
            give(dst, [c], (1 - r["k"]) / e(c))


def _inner(L):
    """Paño interior con superficie de verdad (el primero suele ser el que atraviesa el fuselaje; vale igual)."""
    return max(L[:2], key=lambda w: w["_p"]["area"])["name"]


def fuselage_aero(B, d, F, an, Vc, extra_cda, foam, xcg):
    """Cuerpo: resistencia (Fuselage), superficie horizontal que adelanta el punto neutro lo que dice el taller y lateral (DATCOM)."""
    isfw = fw.is_fw(d)
    if F is None:
        P = d.get("pod") if isfw else None
        if not (P and P["on"]):
            if extra_cda > 0:
                B.fus.append(El(name="Fuselaje", mass=0.0, collide=0, extentsX=.05, extentsY=.05, extentsZ=.05, CDX=extra_cda / .0025))
            return
        zb = fw.pod_zb(d)
        L, W, H, x0, zc = P["length"], P["width"], P["height"], P["x"], zb + P["height"] / 2
        wet, side = 2 * (W + H) * L * .85, 0
    else:
        X = np.linspace(0, F.Ln, 41)
        R = [pm.body_ring(F, x) for x in X]
        per = np.array([np.linalg.norm(q - np.roll(q, -1, 0), axis=1).sum() for q in R])
        zz = np.array([pm.body_z(F, x) for x in X])
        L, W, H, x0, zc = F.Ln, F.W, F.H, 0.0, float(((zz[:, 0] + zz[:, 1]) / 2).mean())
        wet, side = float(np.trapezoid(per, X)), float(np.trapezoid(zz[:, 0] - zz[:, 1], X))
    Re = max(Vc * L / 1000 / VISC, 1e4)
    fr = L / math.sqrt(W * H)
    cda = .455 / math.log10(Re) ** 2.58 * (1 + 60 / fr ** 3 + fr / 400) * wet / 1e6 * (1.6 if foam else 1.35) + extra_cda
    ty = getattr(F, "ty", 0.0) if F is not None else 0.0
    at = ((ty, "_R"), (-ty, "_L")) if ty else ((0.0, ""),)      # dos cuerpos: lo del cuerpo, en los dos
    if ty:
        cda -= extra_cda / 2
    for y, sfx in at:
        f = El(name="Fuselaje" + sfx).vec("position", P3((x0 + L / 2, y, zc)))
        f.update(extentsX=L / 1000, extentsY=W / 1000, extentsZ=H / 1000, mass=0.0, collide=0, CDX=cda / (W * H / 1e6), CDY=.3, CDZ=.3)
        B.fus.append(f)
    B.info["fuselage_cda"] = cda * len(at)
    if isfw or not an:
        return
    den = sum(r["eta"] * r["a"] * r["S"] * r["k"] for r in an["rows"])
    np0 = sum(r["eta"] * r["a"] * r["S"] * r["k"] * r["x25"] for r in an["rows"]) / den
    sh = np0 - an["np"]                                         # mm que el fuselaje adelanta el punto neutro
    xf = x0 + .25 * L
    Sf = L * W
    if sh > .1 and an["np"] - xf > .05 * L:
        af = den * sh / (Sf * (an["np"] - xf))
    else:                                                       # el ala va casi en el morro: superficie corta justo delante
        xf = an["np"] - .6 * an["mac"]
        Sf = .5 * an["mac"] * W
        af = den * sh / (Sf * (an["np"] - xf))
    af /= len(at)
    ch, AR = Sf / W, 1.0                                        # (con un alargamiento diminuto PicaSim triplica la pendiente en cuanto hay algo de derrape)
    B.foils["Perfil_Cuerpo"] = Foil(af, 0, 0, 1, -1, 0.0, AR, "Fuselaje visto desde arriba", True)
    for y, sfx in at:
        ctr = P3((xf + .25 * ch, y, zc))
        w = El(name="Cuerpo_horizontal" + sfx, aerofoil="Perfil_Cuerpo").vec("position", ctr - (0, W / 2000, 0))
        w.update(extentsX=ch / 1000, extentsY=W / 1000, extentsZ=.002, mass=0.0, collide=0, wingAspectRatio=AR, wingSpanEfficiency=.8)
        w["_p"], w["_foil"], w["_kind"] = {"ac": P3((xf, y, zc)), "center": ctr}, "Perfil_Cuerpo", "body"
        B.wings.append(w)
    Hm = side / L
    as_, ARs = .080 * L / max(xcg - .25 * L, .15 * L), 1.0     # DATCOM: par de guiñada del cuerpo = 0,0014 por grado × área lateral × largo, medido en el CG
    B.foils["Perfil_Costado"] = Foil(as_, 0, 0, 1, -1, 0.0, ARs, "Fuselaje visto de lado", True)
    R = np.column_stack([(1, 0, 0), (0, 0, 1), (0, -1, 0)]).astype(float)
    for y, sfx in at:
        w = El(name="Cuerpo_costado" + sfx, aerofoil="Perfil_Costado").vec("position", P3((x0 + L / 2, y, zc - Hm / 2))).vec("rotation", rotvec(R))
        w.update(extentsX=L / 1000, extentsY=Hm / 1000, extentsZ=.002, mass=0.0, collide=0, wingAspectRatio=ARs, wingSpanEfficiency=.8)
        w["_p"], w["_foil"], w["_kind"] = {"ac": P3((.25 * L, y, zc)), "center": P3((x0 + L / 2, y, zc))}, "Perfil_Costado", "body"
        B.wings.append(w)


def extra_drag(d, F, surfs, eng, foam):
    """Área de resistencia (m²) de lo que no es ala ni fuselaje: ruedas, alambres, montantes, góndolas, flotadores."""
    if not ac.is_v3(d) or F is None:
        return 0.0, 0.0
    from mech3d import aircraft_body as B
    q = 0.0
    g = B.gear_layout(d, F, surfs)
    wh = 0.0
    if g:
        for w in g["wheels"]:
            n = 2 if w["id"] == "wheel_R" or F.ty else 1
            ln = float(np.linalg.norm(np.diff(np.array(w["leg"], float), axis=0), axis=1).sum())
            wh += n * ((.13 * 1.5 if d["gear"].get("spats") and n == 2 else .32) * w["D"] * w["w"] + 1.1 * ln * d["gear"]["wire_d"])
        if g["kind"] == "floats":
            q += 2 * .22 * g["float"]["w"] * g["float"]["h"]
        if g.get("tip"):
            q += 2 * .22 * g["tip"]["w"] * g["tip"]["h"]
    sp = B.amphi.data(d, F)
    if sp:
        q += 2 * .05 * (sp["y1"] - sp["y0"]) * .75 * sp["c0"]
    st = d.get("struts") or {}
    for m in B.strut_data(d, F, surfs):
        if m["kind"] == "wing":
            ln = math.dist(m["bot"], m["top"])
        else:
            f = B._strut_feet(d, F, m)
            ln = 2.6 * abs(f["hi"][0][1] - f["lo"][0][1])
        q += 2 * .35 * ln * st["t"]
    for n in B.nacelles(d, F, surfs):
        q += n["sides"] * .15 * math.pi / 4 * n["D"] ** 2
    b = B.boom_data(d, F, surfs)
    if b:
        q += b["sides"] * .02 * (b["x1"] - b["x0"]) * b["d"]
    return q / 1e6, wh / 1e6


# ----------------------------------------------------------------------------------------------------------- hélices (elementos de pala, como PicaSim)
def prop_state(p, W, v):
    """(empuje N, par N·m) de la hélice girando a W rad/s con avance v m/s. p = atributos del elemento PropellerEngine."""
    R, c, n = p["radius"], p["bladeChord"], 4
    T = Q = 0.0
    AR = R / c
    for i in range(n):
        r = (i + .5) * R / n
        be = math.atan2(p["pitch"], 2 * math.pi * r)
        U = W * r
        af = -math.atan2(v, U) if U or v else 0.0
        al = be + af
        cl = p["CL0"] + p["CLPerDegree"] * math.degrees(al)
        cd = p["CD0"] + cl * cl * p["CDInducedMultiplier"] / (math.pi * AR)
        st = math.radians(p["stallAngle"])
        sep = min((abs(al) - st) / math.radians(5), 1.0) if abs(al) > st else 0.0
        if sep:
            cl = cl * (1 - sep) + sep * 1.1 * math.sin(2 * al)
            cd = cd * (1 - sep) + sep * abs(1.5 * math.sin(al))
        q = .5 * RHO * (U * U + v * v) * c * R / n
        T += q * (cl * math.cos(af) + cd * math.sin(af))
        Q += q * (cd * math.cos(af) - cl * math.sin(af)) * r
    return T * p["numBlades"], Q * p["numBlades"]


def prop_torque(p, T, v):
    """Par (N·m) que hace falta para dar el empuje T volando a v."""
    lo, hi = 0.0, abs(p["maxRPM"]) * math.pi / 30
    for _ in range(40):
        W = (lo + hi) / 2
        lo, hi = (W, hi) if prop_state(p, W, v)[0] < T else (lo, W)
    return max(prop_state(p, hi, v)[1], 0.0)


def add_engines(B, d, eng, E, T, Vs):
    """PropellerEngine / JetEngine con el empuje estimado del diseño. Vs = velocidad de pérdida (m/s)."""
    st = 0.0
    for i, e in enumerate(eng):
        pos = P3((e["xp"], e["y"], e["z"]))
        if e["kind"] == "edf":
            Ts = E["edf_T"]
            Ve = math.sqrt(Ts / (RHO * math.pi / 4 * (e["D"] / 1000) ** 2 * .85))
            q = El(name=e["name"]).vec("position", pos)
            q.update(controlPerChannel3=1.0, controlRate=1.2, controlExp=1.0, maxForce=2 * Ts, minSpeed=-Ve, maxSpeed=Ve, audioFile="SystemData/Audio/Motor22050Mono.raw",
                     audioSampleRate=22050, audioRadius=.3, audioMinVolume=0.0, audioMaxVolume=.9, audioMinFreqScale=.6, audioMaxFreqScale=1.9)
            B.jets.append(q)
            st += Ts
            continue
        R = e["D"] / 2000
        Ps = .78 * E["Pm"]                                      # vatios en el eje
        Ts = (.60 * Ps * math.sqrt(2 * RHO * math.pi * R * R)) ** (2 / 3)       # teoría del disco con rendimiento 0,60 en estático
        Vp = max(2.7 * Vs, 14.0)                                # velocidad de paso: para volar holgado
        if T.get("wkg", 0) >= 260:
            Vp *= 1.35
        p = El(name=e["name"]).vec("position", pos)
        p.update(numBlades=2, radius=R, pitch=.5 * 2 * R, bladeChord=max(.15 * R, .006), CL0=.35, CLPerDegree=.1, CD0=.035, CDInducedMultiplier=2.0, stallAngle=11.0,
                 maxTorque=1.0, frictionTorque=0.0)
        rpm = 9000.0
        for _ in range(30):                                     # paso y vueltas para ese empuje y esa velocidad de paso
            p["pitch"] = min(max(Vp / (rpm / 60), .38 * 2 * R), 1.0 * 2 * R)
            t, _q = prop_state(p, rpm * math.pi / 30, 0.0)
            rpm = .5 * rpm + .5 * rpm * math.sqrt(Ts / max(t, 1e-6))
        t, q = prop_state(p, rpm * math.pi / 30, 0.0)
        Im = E["prop_g"] / 1000 * (2 * R) ** 2 / 12 * 1.4 + 2e-6
        p.update(maxTorque=6 * q, frictionTorque=.04 * q, maxRPM=rpm * 1.04, inertia=max(Im, 5e-6), controlExp=.65, controlRate=6.0, controlPerChannel3=1.0,
                 aeroTorqueScale=1.0, washRotationFraction=0.0, propDiskAreaScale=.4)
        if len(eng) > 1 and e["y"] < -1:                        # en el ala izquierda giran al revés: los pares se anulan
            p["maxRPM"] = -p["maxRPM"]
        p.update(colourX=.25, colourY=.25, colourZ=.28, colourW=.14, audioFile="SystemData/Audio/Motor22050Mono.raw", audioSampleRate=22050, audioRadius=.2,
                 audioMinVolume=0.0, audioMaxVolume=round(1 / math.sqrt(len(eng)), 3), audioMinFreqScale=.2, audioMaxFreqScale=1.3)
        B.engines.append(p)
        st += Ts
        B.crash.append(El(type="box", name="Golpe_" + e["name"], engineName=e["name"], crashPropSpeed=30.0).vec("position", pos)
                       .vec("rotation", (45.0, 0, 0)).vec("extents", (.008, 1.25 * R, 1.25 * R)))
        for w in B.wings:                                       # estela de la hélice en lo que tiene detrás
            q_ = w["_p"].get("ac")
            if w["_kind"] == "body" or q_ is None or "washFromEngineName" in w:
                continue
            back, off = pos[0] - q_[0], math.hypot(q_[1] - pos[1], q_[2] - pos[2])
            near = R * 1.05 + .02
            if back > 0 and off < near + .5 * abs(w["extentsY"]):
                cov = min(1.0, 2 * near / max(abs(w["extentsY"]), 1e-3)) if w["_kind"] not in ("htail", "vtail") else 1.0
                w["washFromEngineName"], w["washFromEngineFraction"] = e["name"], round((.5 if w["_kind"] in ("htail", "vtail") else .3) * cov, 3)
    B.info["static_thrust_n"] = st


# ----------------------------------------------------------------------------------------------------------- tren
def add_gear(B, d, F, surfs, mass, notes):
    """Ruedas con muelle, patín, flotadores y panza. → altura del suelo en marco PicaSim (m) si va sobre ruedas, o None."""
    from mech3d import aircraft_body as BB
    g = BB.gear_layout(d, F, surfs) if ac.is_v3(d) and F is not None else None
    if not g:
        return None
    ty = F.ty                                                   # dos cuerpos: una rueda debajo de cada uno
    W = [(dict(q, id="wheel_R", y=ty) if ty else q, sg) for q in g["wheels"] for sg in ((1, -1) if ty or q["id"] == "wheel_R" else (1,))]
    at = ((ty, "_R"), (-ty, "_L")) if ty else ((0, ""),)
    n = max(len(W), 1)
    k = 520.0                                                   # N/m por kg de avión
    sag = G / (k * n)
    for q, sg in W:
        axle = P3((q["x"], sg * q["y"], q["z"]))
        r = q["D"] / 2000
        leg = max(.6 * r, .03)
        w = El(name="Rueda_morro" if q["id"] != "wheel_R" else "Rueda_" + ("R" if sg > 0 else "L")).vec("position", axle + (0, 0, leg)).vec("direction", (0, 0, -1)).vec("axle", (0, 1, 0))
        w.update(suspensionRestLength=leg + sag, wheelRadius=r, suspensionStiffness=k, suspensionDampingRatio=.3, suspensionCompressionDampingRatio=.35,
                 maxSuspensionTravelCm=max(1.5, .8 * leg * 100), maxSuspensionForce=60 * mass * G / n, suspensionCrashForce=18 * mass * G / n, wheelFriction=1.0, rollInfluence=.6,
                 brake=.05 * mass * G / n, brakePerChannel3=-.8, unretractedDrag=0.0)
        if q["id"] != "wheel_R":
            w["anglePerChannel2"] = -14.0
        B.wheels.append(w)
    if g.get("skid_x") is not None:
        X = g["skid_x"]
        zb = F.bot(X)
        B.shapes += [El(type="box", name="Patin_cola" + sfx, mass=.001, collide=1).vec("position", P3((X + 2, y, zb - 5))).vec("extents", (.02, .006, .018)) for y, sfx in at]
    if g["kind"] == "skid":
        xm = (g["x0"] + g["x1"]) / 2
        B.shapes += [El(type="box", name="Quilla" + sfx, mass=.001, collide=1).vec("position", P3((xm, y, g["ground"] + 6))).vec("extents", ((g["x1"] - g["x0"]) / 1000, .006, .012)) for y, sfx in at]
    if g["kind"] == "floats":
        q = g["float"]
        for sg in (1, -1):
            B.shapes.append(El(type="box", name="Flotador_" + ("R" if sg > 0 else "L"), mass=.001, collide=1).vec("position", P3((q["x"] + .5 * q["L"], sg * q["y"], q["zd"] - q["h"] / 2)))
                            .vec("extents", (.8 * q["L"] / 1000, q["w"] / 1000, q["h"] / 1000)))
    if g["kind"] in ("floats", "hull"):
        notes.append("PicaSim no simula el agua: el hidro se lanza con la mano y aterriza resbalando sobre la hierba.")
    return min(w["positionZ"] - w["suspensionRestLength"] + sag - w["wheelRadius"] for w in B.wheels) if B.wheels else None


# ----------------------------------------------------------------------------------------------------------- comprobar y trimar (el mismo cálculo que hace PicaSim con sus paños)
class Flight:
    """Fuerzas y momentos de los elementos ya escritos. Sirve para dejar el avión trimado; la prueba independiente está en test_picasim.py."""

    def __init__(self, B, cg, mass):
        self.B, self.cg, self.m = B, np.asarray(cg, float), mass
        self.S = []
        for w in B.wings:
            f, R = B.foils[w["_foil"]].p, rotmat(w.get3("rotation"))
            n = int(w.get("numSections", 1))
            for i in range(n):
                p = w.get3("position") + R[:, 1] * w["extentsY"] * (i + .5) / n
                self.S.append((w, f, R, p, w["extentsX"], abs(w["extentsY"]) / n))

    def solve(self, V, al, ctrl, thrust=0.0):
        """Fuerza y momento (respecto del CG) en marco del avión, con incidencia al (rad) y mandos ctrl {canal: valor}."""
        v = V * np.array([-math.cos(al), 0, math.sin(al)])      # aire respecto del avión
        F, M = np.zeros(3), np.zeros(3)
        done, wash = {}, {}
        for lvl in (0, 1, 2):
            for w in self.B.wings:
                deps = [w.get(f"washFromWingName{i}") for i in range(1, 5) if w.get(f"washFromWingName{i}")]
                if w["name"] in done or any(q not in done for q in deps):
                    continue
                air = v + sum((w[f"washFromWingFraction{i + 1}"] * wash[q] for i, q in enumerate(deps)), np.zeros(3))
                L = [self._sec(s, air, ctrl) for s in self.S if s[0] is w]
                done[w["name"]] = 1
                wash[w["name"]] = sum((q[2] for q in L), np.zeros(3)) / len(L)
                for f, m, _ in L:
                    F, M = F + f, M + m
        for f in self.B.fus:
            F = F + .5 * RHO * v * np.abs(v) * np.array([f.get("CDX", 0) * f["extentsY"] * f["extentsZ"], f.get("CDY", 0) * f["extentsX"] * f["extentsZ"], f.get("CDZ", 0) * f["extentsX"] * f["extentsY"]])
        for w in self.B.wheels:
            F = F + .5 * RHO * w.get("unretractedDrag", 0) * v * np.abs(v)
        if thrust:
            E = self.B.engines + self.B.jets
            for e in E:
                t = np.array([thrust / len(E), 0, 0])
                F, M = F + t, M + np.cross(e.get3("position") - self.cg, t)
        return F, M

    def _sec(self, s, air, ctrl):
        w, f, R, p, c, b = s
        a = R.T @ air
        V2 = float(a @ a)
        ht = math.hypot(a[0], a[1])
        al = math.atan2(a[2], ht if a[0] < 0 else -ht)
        u = w.get("trimControl", 0.0) + sum(w.get(f"controlPerChannel{n}", 0) * x for n, x in ctrl.items())
        u = max(-1.0, min(1.0, u)) if "controlClamp" in w else u
        de = u * w.get("degreesPerControl", 0.0)
        kf = 1 / (1 + V2 / w.get("controlHalfSpeed", 100.0) ** 2)
        E = w.get("flapFraction", 0.0)
        al2 = al + math.asin(E * math.sin(math.radians(de))) * kf
        be = math.atan2(abs(a[1]), abs(a[0]))
        AR = (w["wingAspectRatio"] * math.cos(be) + math.sin(be)) ** 2 / w["wingAspectRatio"]
        k = lift_scale(AR)
        ks = min(max(k, .3), 1.0)
        x = math.degrees(al2) * ks
        hi, lo = f["positiveAttachedAngle"], f["negativeAttachedAngle"]
        e = (x - hi) / f["positiveStallRange"] if x > hi else (x - lo) / f["negativeStallRange"] if x < lo else 0.0
        fl = .5 + .5 * math.cos(math.pi * min(e, 1.0))
        CL = fl * (f["CL0"] + f["CLPerDeg"] * x) * k / ks + (1 - fl) * 1.1 / (1 + 1 / AR) * math.sin(2 * al2) + w.get("CLPerDegree", 0) * de * kf * (1 - .7 * (1 - fl))
        re = (max(math.sqrt(V2) * c / VISC / f["refRe"], f["minReFrac"])) ** f["CDPower"]
        td = 1 - fl + fl * f["dragBucketFactor"] * _bucket(x, f)
        CDs = .1 + (2 - .82 * (1 - math.exp(-17 / max(AR, 1 / AR))) - .1) * abs(math.sin(al2))
        CD = (1 - td) * f["CDFlying"] * re + td * CDs + fl * re * CL * CL / (math.pi * AR * w["wingSpanEfficiency"]) + fl * re * w.get("CDPerDegree", 0) * 45 * (1 - math.cos(math.radians(de)))
        CM = (f["CM0"] + w.get("CMPerDegree", 0) * de) * fl
        d_ = air / math.sqrt(V2)
        r_ = np.cross(R[:, 2], d_)
        r_ /= np.linalg.norm(r_)
        l_ = np.cross(d_, r_)
        q = .5 * RHO * V2 * c * b
        F = q * (CL * l_ + CD * d_)
        P = p + R[:, 0] * fl * .25 * c
        M = np.cross(P - self.cg, F) - CM * q * c * np.cross(d_, l_)
        return F, M, (2 / math.pi * CL / AR * a[0]) * l_

    def trim(self, V, ch=1):
        """Vuelo recto y nivelado a V: (incidencia en rad, elevador en unidades del canal, empuje N) o None."""
        al, de, W = math.radians(3), 0.0, self.m * G
        T = 0.0
        for it in range(40):
            def res(a, e):
                F, M = self.solve(V, a, {ch: e}, T)
                return np.array([F[2] * math.cos(a) + F[0] * math.sin(a) - W, M[1]]), -(F[0] * math.cos(a) - F[2] * math.sin(a)) + T * math.cos(a)
            r, D = res(al, de)
            J = np.column_stack([(res(al + 1e-3, de)[0] - r) / 1e-3, (res(al, de + 1e-2)[0] - r) / 1e-2])
            if abs(np.linalg.det(J)) < 1e-12:
                return None
            st = np.linalg.solve(J, -r)
            al += float(np.clip(st[0], -.05, .05))
            de += float(np.clip(st[1], -.3, .3))
            if abs(de) > 3 or abs(al) > .6:
                return None
            T = max(D, 0.0) if (self.B.engines or self.B.jets) else 0.0
            if abs(st[0]) < 1e-5 and abs(st[1]) < 1e-4 and it > 4:
                return al, de, T
        return None


def _bucket(x, f):
    a, b = f["dragBucketLowerAngle"], f["dragBucketUpperAngle"]
    t = min(max((abs(x - (a + b) / 2) - (b - a) / 2) / (.2 * (b - a)), 0), 1)
    return t * t * (3 - 2 * t)


# ----------------------------------------------------------------------------------------------------------- exportar
class Package:
    def __init__(self, folder, files, settings, report):
        self.folder, self.files, self.settings, self.report = folder, files, settings, report
        # folder: Mech3D_<nombre>; files: {ruta dentro de la carpeta: bytes}; settings: bytes de UserSettings/Aeroplane/<folder>.xml


INFO = {"print3d": "Avión impreso en 3D", "foamboard": "Avión de foamboard"}


def export(design, kind="print3d", name=None):
    """Diseño (tal cual lo manda la página) → Package listo para copiar a PicaSim."""
    if not isinstance(design, dict):
        raise PicaError("El diseño debe ser un objeto JSON.")
    if kind not in KINDS:
        raise PicaError("Tipo de avión no válido: usa print3d o foamboard.")
    raw = design
    if isinstance(raw.get("radio"), dict):                      # servos puestos solos: los de este avión y esta forma de construirlo
        from mech3d import radio_links as rl
        raw = rl.resolve(raw, kind)
    d = ac.normalize_design(raw)
    if kind == "foamboard":
        d = fw.en_espuma(d, raw)
    title = title_of(name or d.get("name"))
    folder = "Mech3D_" + safe_name(name or d.get("name"))
    foam = kind == "foamboard"
    notes, isfw = [], fw.is_fw(d)
    F = None if isfw else ac.make_fus(d)
    surfs = ac.surfaces(d)
    st = ac.flight_stats(d)
    an = None if isfw else aa.analyse(d)
    T = type_row(raw)
    ctr = _controls(d, F, surfs)
    eng = pm.engines(d, F, surfs)
    for e in eng:
        if e["D"] is None:                                      # avión clásico: la hélice que propone el asistente
            e["D"] = min(max(round((T.get("prop") or .24) * d["wing"]["span"] / 25.4 * 2) / 2, 4), 18) * 25.4
    n_servo = sum(surfs[c["surf"]].sides for c in ctr)
    E = electronics(T, d, eng, n_servo)
    RT, expo, servos, chk = _radio(d, raw, kind, ctr, surfs, notes)
    foam_p, parts, dv, W = None, None, d, None
    if foam:
        from mech3d import radio_links as rl
        foam_p = rl.foam_of(raw, d)
        if not isfw:
            if not ac.is_v3(d):
                dv = ac.normalize_design(pm.as_v3(raw))
            parts, ctx = pm.foam_parts(dv, foam_p)
            W = ctx.get("W")
        elif foam_p.get("wing_tech"):
            from mech3d import foam_wing_use as use
            W = {"wing": use.fw_wing(d, foam_p)}
    # --- física
    B = Build()
    surfaces_to_wings(B, d, surfs, ctr, RT, expo, an, foam, foam_p, W)
    add_wash(B, d, an)
    target, xcg = float(d["mass"]["target_g"]), float(st["cg_x"])
    Vs = st["stall_kmh"] / 3.6
    cda, wheel = extra_drag(d, F, surfs, eng, foam)
    fuselage_aero(B, d, F, an, 1.6 * Vs, cda, foam, xcg)
    add_engines(B, d, eng, E, T, Vs)
    MS = Masses(getattr(F, "ty", 0.0) if F is not None else 0.0)
    if foam:
        foam_masses(d, raw, foam_p, parts, F, surfs, MS, W)
    else:
        printed_masses(d, F, surfs, MS)
    equipment(d, E, eng, F, surfs, ctr, servos, MS)
    surf_x = {}
    for k in surfs:                                             # centro de masa de los paños de cada superficie (mm, nuestro marco)
        L = [w for w in B.wings if w["_kind"] == k]
        ar = np.array([w["_p"]["area"] for w in L])
        surf_x[k] = -1000 * float(ar @ np.array([w["_p"]["center"][0] for w in L]) / ar.sum())
    bal = close_masses(MS, d, F, E, eng, target, xcg, surf_x, notes)
    ground = add_gear(B, d, F, surfs, target / 1000, notes)
    if wheel and B.wheels:
        for w in B.wheels:
            w["unretractedDrag"] = wheel / len(B.wheels)
    cg = _place_masses(B, MS, surfs, target, xcg)
    _collision(B, d, F)
    # --- trimado y lanzamiento
    fl = Flight(B, cg, target / 1000)
    trim = None
    Vc = 1.55 * Vs
    ele = [w for w in B.wings if w.get("controlPerChannel1")]
    if ele:
        r = fl.trim(Vc)
        if r and abs(r[1]) <= .75:
            for w in ele:
                w["trimControl"] = w["controlPerChannel1"] * r[1]        # (Flight no aplica la expo: el trimado va en unidades del mando)
            up = max((-w["trimControl"] * w["degreesPerControl"] for w in ele), key=abs)      # + = borde de fuga arriba
            q = -sum(math.copysign(prop_torque(e, r[2] / len(B.engines), Vc), e["maxRPM"]) for e in B.engines) if r[2] > 0 else 0.0
            ail = [w for w in B.wings if w.get("controlPerChannel0")]
            if ail and abs(q) > 1e-6:                           # alerón trimado contra el par de la hélice a velocidad de crucero
                roll = lambda u: fl.solve(Vc, r[0], {0: u}, r[2])[1][0]
                u = -q / ((roll(.05) - roll(-.05)) / .1)
                for w in ail:
                    w["trimControl"] = w.get("trimControl", 0.0) + w["controlPerChannel0"] * max(-.25, min(.25, u))
            arm = float(np.mean([e["positionZ"] for e in B.engines + B.jets]) - cg[2]) if B.engines or B.jets else 0.0
            if arm * B.info["static_thrust_n"] > .06 * target / 1000 * G * an_mac(an, st) / 1000 * 4:
                notes.append("El motor va muy por encima del centro de gravedad: al dar gas baja el morro. Acelera poco a poco y tira un poco del elevador (el de verdad hará lo mismo; ayuda inclinar el motor hacia arriba).")
            trim = {"alpha_deg": round(math.degrees(r[0]), 2), "elevator_deg": round(up, 2), "speed_ms": round(Vc, 1), "thrust_n": round(float(r[2]), 2)}
        else:
            notes.append("No se encontró un trimado cómodo para vuelo recto: trima el elevador en PicaSim (o revisa el centro de gravedad en el taller).")
    else:
        notes.append("Este diseño no tiene mando de cabeceo: en PicaSim no podrás subir ni bajar el morro.")
    # --- modelo 3D
    if foam:
        M = pm.foam(d, raw, F, surfs, ctr, eng, dv, parts if not isfw else dict(foam_p, _wc=W["wing"] if W else None))
    else:
        M = pm.printed(d, raw, F, surfs, ctr, eng)
    tex = pm.atlas(d, raw, foam=foam)
    if dv is not d:                                             # clásico en foamboard: las bisagras, las de sus planchas
        Fv, sv = ac.make_fus(dv), ac.surfaces(dv)
        _animate(B, M, dv, sv, _controls(dv, Fv, sv), eng, True)
    else:
        _animate(B, M, d, surfs, ctr, eng, foam)
    if not B.wheels:
        notes.append("No lleva ruedas: en PicaSim sale lanzado a mano.")
    if MS.ty:
        notes.append("Lleva dos motores que giran al revés el uno del otro, y los dos obedecen al mismo gas. Si en el de verdad se para uno, el avión gira hacia ese lado: corta el gas y planea.")
    files = OrderedDict()
    base = f"UserData/Aeroplanes/{folder}"
    files["Aeroplane.xml"] = _aeroplane_xml(B, d, base, title, an, st, surfs, kind).encode("utf-8")
    for k, f in B.foils.items():
        files[k + ".xml"] = ("<!-- Perfil calculado por Mech3D (teoría de perfil delgado). CL0 ya va corregido por el alargamiento del ala. -->\n" + _xml("Aerofoil", f.p, "")).encode("utf-8")
    files["modelo.ac"] = M.ac("textura.png").encode("ascii")
    files["textura.png"] = _img(tex, "PNG")
    im = M.picture(tex, 256)
    b = io.BytesIO()
    im.save(b, "JPEG", quality=88)
    files["miniatura.jpg"] = b.getvalue()
    rep = {"name": title, "folder": folder, "kind": kind, "mass_g": round(target, 1), "cg_x": round(xcg, 1), "cg_m": [round(float(v), 5) for v in cg], "np_x": st.get("np_x"),
           "mac": st.get("mac_ref") or st.get("mac"), "static_margin": st.get("static_margin"), "stall_kmh": st["stall_kmh"], "balance": bal, "trim": trim,
           "static_thrust_n": round(float(B.info.get("static_thrust_n", 0.0)), 2), "triangles": M.triangles(), "parts": len(B.wings), "radio": bool(chk), "wheels": len(B.wheels),
           "controls": [{"name": n, "side": sd, "deg": {k: round(v, 1) for k, v in r["mix"].items()}} for (n, sd), r in RT.items()], "notes": notes, "menu": title}
    files[MARK] = json.dumps({"app": APP, "version": 1, "name": title, "folder": folder, "kind": kind,
                              "nota": "Carpeta hecha por Mech3D. Mientras este archivo esté aquí, Mech3D puede reemplazarla si exportas otra vez el mismo avión."}, ensure_ascii=False, indent=1).encode("utf-8")
    settings = _settings_xml(d, raw, base, title, kind, st, B, ground, cg, T, F).encode("utf-8")
    pk = Package(folder, files, settings, rep)
    pk.mesh, pk.build, pk.masses = M, B, MS
    return pk


def an_mac(an, st):
    return an["mac"] if an else st["mac"]


def _controls(d, F, surfs):
    L = pm.controls(d, F, surfs)
    ids = {}
    for k in surfs:
        if k in ac.WING_KINDS and isinstance(d[k].get("controls"), list):
            ids[k] = d[k]["controls"]
    for c in L:                                                 # id del mando en el diseño (para casar con el bloque radio)
        if c["surf"] in ids:
            q = [x for x in ids[c["surf"]] if x["type"] == c["type"]]
            s = surfs[c["surf"]]
            c["cid"] = min(q, key=lambda x: abs((x["start"] + x["end"]) / 2 * s.L - (c["sa"] + c["sb"]) / 2))["id"] if q else None
    return L


def _img(a, fmt):
    from PIL import Image
    b = io.BytesIO()
    Image.fromarray(a).save(b, fmt, optimize=True)
    return b.getvalue()


def _place_masses(B, MS, surfs, target, xcg):
    """Reparte las masas: las de cada ala en sus paños (por área) y el resto en cajas. Cierra el CG exacto moviendo la caja más pesada del equipo.
    → CG en marco PicaSim (m)."""
    for m in MS.L:
        if m["tag"].startswith("surf:"):
            L = [w for w in B.wings if w["_kind"] == m["tag"][5:]]
            A = sum(w["_p"]["area"] for w in L)
            for w in L:
                w["mass"] += m["g"] / 1000 * w["_p"]["area"] / A
    box = [m for m in MS.L if m["tag"] in ("box", "eq")]
    ALL = [m for m in MS.L if m["tag"] == "fus"]
    for ty, sfx in ((MS.ty, "_R"), (-MS.ty, "_L")) if MS.ty else ((0.0, ""),):
        fus = [m for m in ALL if not ty or m["c"][1] * ty > 0]  # (dos cuerpos: cada uno, el suyo)
        if not fus:
            continue                                            # el fuselaje, en 4 cajas a lo largo
        x = np.array([m["c"][0] for m in fus])
        lo, hi = min(m["c"][0] - m["e"][0] / 2 for m in fus), max(m["c"][0] + m["e"][0] / 2 for m in fus)
        for i in range(4):
            a, b = lo + (hi - lo) * i / 4, lo + (hi - lo) * (i + 1) / 4
            q = [m for m, v in zip(fus, x) if a <= v < b or i == 3 and v >= b]
            if not q:
                continue
            g = sum(m["g"] for m in q)
            c = sum(m["g"] * m["c"] for m in q) / g
            e = np.array([b - a, max(m["e"][1] + 2 * abs(m["c"][1] - ty) for m in q), max(m["e"][2] for m in q)])
            box.append({"name": f"Fuselaje_{i + 1}{sfx}", "g": g, "c": c * (1, 0, 1) + (0, ty, 0), "e": e, "tag": "fus"})
    small = [m for m in box if m["g"] < 1.0]                    # migajas: a la caja más cercana
    big = [m for m in box if m["g"] >= 1.0] or box
    for m in small if big is not box else []:
        q = min(big, key=lambda v: float(np.linalg.norm(v["c"] - m["c"])))
        q["c"] = (q["c"] * q["g"] + m["c"] * m["g"]) / (q["g"] + m["g"])
        q["g"] += m["g"]
    names = {}
    for m in big:
        n = safe_name(m["name"])
        names[n] = names.get(n, 0) + 1
        B.shapes.append(El(type="box", name=n + (f"_{names[n]}" if names[n] > 1 else ""), mass=m["g"] / 1000, collide=0).vec("position", P3(m["c"])).vec("extents", np.asarray(m["e"]) / 1000))

    def centre():
        L = [(w["mass"], w["_p"]["center"]) for w in B.wings] + [(s["mass"], s.get3("position")) for s in B.shapes]
        t = sum(q[0] for q in L)
        return t, sum((q[0] * q[1] for q in L), np.zeros(3)) / t
    t, c = centre()
    B.shapes[0]["mass"] += 0.0
    k = target / 1000 / t                                       # (patines y quillas pesan 1 g: se compensa)
    for w in B.wings + B.shapes:
        w["mass"] *= k
    t, c = centre()
    h = max((s for s in B.shapes if s["collide"] == 0), key=lambda s: s["mass"])
    h["positionX"] += (-xcg / 1000 - c[0]) * t / h["mass"]
    h["positionY"] -= c[1] * t / h["mass"]
    return centre()[1]


def _collision(B, d, F):
    """Cajas que chocan con el suelo, sin peso: el cuerpo en 3 trozos (las alas ya chocan por sus paños)."""
    if F is None:
        P = d.get("pod")
        if P and P["on"]:
            zb = fw.pod_zb(d)
            B.shapes.append(El(type="box", name="Choque_capsula", mass=0.0, collide=1).vec("position", P3((P["x"] + P["length"] / 2, 0, zb + P["height"] / 2)))
                            .vec("extents", (P["length"] / 1000, .8 * P["width"] / 1000, P["height"] / 1000)))
        return
    X = np.linspace(0, F.Ln, 4)
    for i, (a, b) in enumerate(zip(X[:-1], X[1:])):
        q = np.linspace(a, b, 7)
        z = np.array([pm.body_z(F, x) for x in q])
        hw = float(np.mean([F.ab(x)[0] for x in q]))
        zt, zb = float(z[:, 0].mean()), float(z[:, 1].mean())
        for y, sfx in ((F.ty, "_R"), (-F.ty, "_L")) if getattr(F, "ty", 0.0) else ((0, ""),):
            B.shapes.append(El(type="box", name=f"Choque_{i + 1}{sfx}", mass=0.0, collide=1).vec("position", P3(((a + b) / 2, y, (zt + zb) / 2))).vec("extents", ((b - a) / 1000, 2 * hw / 1000, (zt - zb) / 1000)))


def _on_plate(V, P1, P2, foam=False):
    """Lleva la bisagra teórica al plano del mando dibujado (una plancha de foam no va justo en la línea media del perfil)."""
    P1, P2 = np.asarray(P1, float), np.asarray(P2, float)
    a = (P2 - P1) / np.linalg.norm(P2 - P1)
    for _ in range(2):
        q = V - P1
        q = q - np.outer(q @ a, a)
        c = q.mean(0) / max(np.linalg.norm(q.mean(0)), 1e-9)
        t = q @ c
        o = float((q @ np.cross(a, c))[t < t.min() + .15 * np.ptp(t)].mean()) * np.cross(a, c)
        P1, P2 = P1 + o, P2 + o
    if foam:                                                    # y a su borde delantero de verdad (en los planos la bisagra puede ir más recta que en la pieza impresa)
        q = V - P1
        u = q @ a
        c = q - np.outer(u, a)
        c = c.mean(0) / max(np.linalg.norm(c.mean(0)), 1e-9)
        t, u0, u1 = q @ c, float(u.min()), float(u.max())
        if u1 - u0 > 20:
            m0, m1 = u < u0 + .25 * (u1 - u0), u > u1 - .25 * (u1 - u0)
            i, j = np.where(m0)[0][t[m0].argmin()], np.where(m1)[0][t[m1].argmin()]
            k = (t[j] - t[i]) / max(u[j] - u[i], 1.0)
            L = float((P2 - P1) @ a)
            P1, P2 = P1 + c * (t[i] - k * u[i]), P2 + c * (t[i] + k * (L - u[i]))
    return P1, P2


def _animate(B, M, d, surfs, ctr, eng, foam=False):
    """ControlSurface: cada objeto con nombre del modelo, su paño y su bisagra en coordenadas del modelo (x derecha, y arriba, z atrás)."""
    mdl = lambda p: np.array([p[1], p[2], p[0]], float) / 1000.0
    for nm in M.o:
        if nm.startswith("Mando_"):
            q = nm[6:]
            sd = q[-1] if q[-2:] in ("_R", "_L") else None
            c = next((c for c in ctr if c["name"] == (q[:-2] if sd else q)), None)
            if c is None:
                continue
            s = surfs[c["surf"]]
            V = np.vstack([p[0] for p in M.o[nm]])
            P1, P2 = pm.hinge_line(s, c)
            P1, P2 = _on_plate(V * (1, -1, 1) if sd == "L" else V[V[:, 1] > 0] if s.sides == 2 and sd is None else V, P1, P2, foam)
            if sd == "L":
                P1, P2 = P1 * (1, -1, 1), P2 * (1, -1, 1)
            own = B.owner.get((c["name"], sd or ("R" if s.sides == 2 else "C")))
            w = next(w for w in B.wings if w["name"] == own)
            ey = rotmat(w.get3("rotation"))[:, 1]               # girar +δ (borde de fuga hacia −z del paño) es girar −δ alrededor de su +y
            e = (P2 - P1) * (-1, -1, 1)
            sign = 1.0 if float(e @ ey) < 0 else -1.0
            if c["type"] == "spoiler":
                sign = -sign                                    # se abre hacia arriba
            B.cs.append(El(name=nm, source=own, angleMultiplier=sign).vec("hingePoint1", mdl(P1)).vec("hingePoint2", mdl(P2)))
        elif nm.startswith("Helice_"):
            e = next(e for e in eng if "Helice_" + e["name"] == nm)
            a = np.array([e["xp"], e["y"], e["z"]], float)
            B.cs.append(El(name=nm, source=e["name"], angleMultiplier=1.0).vec("hingePoint1", mdl(a)).vec("hingePoint2", mdl(a - (50.0, 0, 0))))


def _aeroplane_xml(B, d, base, title, an, st, surfs, kind):
    span = max(2 * abs(s.wpoint(1.0, .4)[1]) for k, s in surfs.items() if k in ac.WING_KINDS) / 1000
    chord = (an["mac"] if an else st["mac"]) / 1000
    strip = lambda e: El((k, v) for k, v in e.items() if not k.startswith("_"))
    o = [f"<!-- {MARK_XML}: {_esc(title).replace('--', '- -')} ({INFO[kind].lower()}). Simulación aproximada. -->\n", "<Physics>\n",
         _xml("Dynamics", El(wingSpan=span, wingChord=chord, CMRollFromY=0.0, friction=.5, frictionScaleX=1.0, frictionScaleY=2.0, frictionScaleZ=2.0), "  "), "  <Aerodynamics>\n"]
    for w in B.wings:
        o.append(_xml("Wing", El(strip(w), aerofoil=f"{base}/{w['aerofoil']}")))
    o += [_xml("Fuselage", f) for f in B.fus] + [_xml("PropellerEngine", e) for e in B.engines] + [_xml("JetEngine", e) for e in B.jets]
    o.append("  </Aerodynamics>\n")
    for sec, tag, L in (("Wheels", "Wheel", B.wheels), ("Geometry", "Shape", B.shapes), ("CrashShapes", "CrashShape", B.crash)):
        if L:
            o += [f"  <{sec}>\n"] + [_xml(tag, e) for e in L] + [f"  </{sec}>\n"]
    o += ["</Physics>\n<Graphics>\n", _xml("Model", El(name=INFO[kind], model3DS=f"{base}/modelo.ac", modelScale=1.0, cullBackFace=1), "  ")] + [_xml("ControlSurface", c, "  ") for c in B.cs]
    o += ["</Graphics>\n<Audio>\n", _xml("AirFlow", El(file="SystemData/Audio/Glider22050Mono.raw", sampleRate=22050, mMinSpeedRelAir=round(.8 * st["stall_kmh"] / 3.6, 1),
          mVolScalePerSpeed=.02, mVolPow=2, mMaxVolume=.12, mFreqScalePerSpeed=.12, mMinFreqScale=.9, mMaxFreqScale=1.3), "  "), "</Audio>\n"]
    return "".join(o)


def _settings_xml(d, raw, base, title, kind, st, B, ground, cg, T, F):
    """UserSettings/Aeroplane/<carpeta>.xml: nombre en el menú, miniatura, lanzamiento y mando preferido."""
    power = bool(B.engines or B.jets)
    flaps = any(w.get("controlPerChannel6") for w in B.wings)
    span = d["wing"]["span"] / 1000
    Vs = st["stall_kmh"] / 3.6
    ctl = "TwoSticksWithFlapsThrottle" if flaps and power else "TwoSticksWithFlaps" if flaps else "TwoSticksWithThrottle" if power else "TwoSticksFourAxisGlider"
    wheels = ground is not None and power
    kg = d["mass"]["target_g"] / 1000
    info = f"{INFO[kind]}, {span:.2f} m y {kg:.2f} kg. {T.get('desc') or 'Diseñado en el taller Mech3D.'} Simulación aproximada."
    e = El(mVersion=1, mType=(2 if power else 1) + 4, mAIType=1 if power else 0, mName=base, mThumbnail=f"{base}/miniatura.jpg", mTitle=title, mInfo=info, mWWW="",
           mPreferredController=f"SystemSettings/Controller/{ctl}.xml", mColourScheme=0)
    if wheels:                                                  # sale desde el suelo, apoyado en sus ruedas
        tail = any(s["name"].startswith("Patin_cola") for s in B.shapes)
        e.update({"mLaunchSpeed": 0.0, "mLaunchAngleUp": round(_sit_angle(B) if tail else 0.0, 1), "mLaunchUp": 0.02, "mLaunchForwards": -1.5, "mLaunchLeft": -2.0, "mLaunchOffsetUp": round(ground, 4)})
    else:
        e.update({"mLaunchSpeed": round(1.5 * Vs, 1), "mLaunchAngleUp": 3.0 if power else -3.0, "mLaunchUp": 1.6, "mLaunchForwards": 1.0, "mLaunchLeft": -1.0, "mLaunchOffsetUp": 0.0})
    e.update({"mRelaunchWhenStationary": 0 if wheels else 1})
    for k, v in (("mCrashDeltaVel", 7.0), ("mCrashDeltaAngVel", 700.0)):
        for a in "xyz":
            e[f"{k}.{a}"] = v
    nose = (0.0 if F is not None else d["wing"]["x"]) / 1000
    e.update({"mFlatLaunchMethod": 0 if power else 1, "mBellyHookOffset.x": round(float(cg[0]) + .02, 4), "mBellyHookOffset.y": 0.0, "mBellyHookOffset.z": round(float(cg[2]) - .04, 4),
              "mNoseHookOffset.x": round(-nose - .02, 4), "mNoseHookOffset.y": 0.0, "mNoseHookOffset.z": round(float(cg[2]) - .02, 4), "mHasVariometer": 0 if power else 1,
              "mChaseCamDistance": round(max(1.6 * span, 1.6), 2), "mChaseCamHeight": round(.35 * span, 2), "mCameraTargetPosFwd": round(float(cg[0]), 3)})
    return f"<!-- {MARK_XML} (carpeta {base.split('/')[-1]}). Si exportas otra vez el mismo avión, este archivo se reemplaza. -->\n" + _xml("AeroplaneSettings", e, "")


def _sit_angle(B):
    """Grados de morro arriba con las ruedas y el patín de cola apoyados."""
    w = B.wheels[0]
    zw = w["positionZ"] - w["suspensionRestLength"] - w["wheelRadius"]
    s = next(s for s in B.shapes if s["name"].startswith("Patin_cola"))
    return math.degrees(math.atan2(s["positionZ"] - s["extentsZ"] / 2 - zw, w["positionX"] - s["positionX"]))


# ----------------------------------------------------------------------------------------------------------- ZIP e instalación
def readme(pk):
    r = pk.report
    f = pk.folder
    es = {"Aleron": "Alerón", "Flaperon": "Flaperón", "Elevon": "Elevón", "Timon": "Timón"}
    ch = {"ail": "alabeo", "ele": "cabeceo", "rud": "guiñada", "flap": "flap", "spoiler": "freno"}
    nm = lambda n: re.sub(r"^[A-Za-z]+", lambda m: es.get(m[0], m[0]), n.replace("_", " "))
    ctl = "\n".join(f"  - {nm(c['name'])}{({'R': ' derecho', 'L': ' izquierdo', 'C': ''})[c['side']]}: " + ", ".join(f"{abs(v):g}° ({ch[k]})" for k, v in c["deg"].items()) for c in r["controls"])
    nl = "\r\n"
    txt = f"""{r['name']} — avión para PicaSim
Hecho con el taller de aviones Mech3D ({INFO[r['kind']].lower()}).

QUÉ ES
Una simulación aproximada de tu avión, con sus medidas, su peso ({r['mass_g']:.0f} g) y su centro de gravedad. Sirve para practicar antes
de volar el de verdad; el de verdad no volará exactamente igual. Hace falta PicaSim 1.9 o más nuevo (es gratis: rowlhouse.co.uk/PicaSim).

CÓMO PONERLO (2 carpetas)
1. Cierra PicaSim. Ábrelo al menos una vez antes, para que cree sus carpetas.
2. Abre la carpeta de datos de PicaSim:
   - Windows: pulsa las teclas Windows + R, escribe  %APPDATA%\\Rowlhouse\\PicaSim  y pulsa Intro.
   - Linux:   ~/.local/share/Rowlhouse/PicaSim   (en el gestor de archivos, Ctrl + L y pega la ruta).
   - Mac:     en el Finder, menú Ir > Ir a la carpeta… y escribe  ~/Library/Application Support/Rowlhouse/PicaSim
3. Copia ahí las dos carpetas de este ZIP: «UserData» y «UserSettings». Si pregunta si quieres combinarlas, di que sí.
   Tienen que quedar así:
     UserData/Aeroplanes/{f}/Aeroplane.xml
     UserSettings/Aeroplane/{f}.xml

CÓMO VOLARLO
Abre PicaSim, elige un avión y ve a la pestaña «User» (Usuario). Se llama «{r['menu']}».

MANDOS (recorrido a tope)
{ctl or '  (sin mandos)'}
{('El elevador ya va trimado para vuelo recto: ' + format(r['trim']['elevator_deg'], '+.1f') + '° (+ es hacia arriba).') if r['trim'] else ''}

BUENO SABER
""" + ("\n".join("- " + n for n in r["notes"]) or "- Nada especial.") + f"""

PARA QUITARLO
Borra la carpeta {f} y el archivo {f}.xml de los sitios de arriba.
"""
    return txt.replace("\n", nl)


def zip_bytes(pk):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("LEEME.txt", "\ufeff" + readme(pk))
        for n, data in pk.files.items():
            z.writestr(f"UserData/Aeroplanes/{pk.folder}/{n}", data)
        z.writestr(f"UserSettings/Aeroplane/{pk.folder}.xml", pk.settings)
    return b.getvalue()


def user_dir():
    """Carpeta de datos de PicaSim en este PC: MECH3D_PICASIM_DIR, o la que usa SDL_GetPrefPath('Rowlhouse', 'PicaSim')."""
    import sys
    e = os.environ.get("MECH3D_PICASIM_DIR")
    if e:
        return os.path.abspath(os.path.expanduser(e))
    if sys.platform.startswith("win"):
        return os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~\\AppData\\Roaming"), "Rowlhouse", "PicaSim")
    if sys.platform == "darwin":
        return os.path.expanduser("~/Library/Application Support/Rowlhouse/PicaSim")
    x = os.environ.get("XDG_DATA_HOME")
    return os.path.join(x if x and os.path.isabs(x) else os.path.expanduser("~/.local/share"), "Rowlhouse", "PicaSim")


def _ours(folder):
    """¿La carpeta lleva nuestra marca? (archivo normal, no un enlace, con nuestro nombre dentro)."""
    p = os.path.join(folder, MARK)
    try:
        if os.path.islink(folder) or os.path.islink(p) or not os.path.isfile(p):
            return False
        with open(p, encoding="utf-8") as f:
            return json.loads(f.read(4096)).get("app") == APP
    except (OSError, ValueError, AttributeError):
        return False


def _ours_xml(p):
    try:
        if os.path.islink(p) or not os.path.isfile(p):
            return False
        with open(p, encoding="utf-8", errors="replace") as f:
            return f.read(200).startswith("<!-- " + MARK_XML)
    except OSError:
        return False


def paths(folder, base=None):
    """(carpeta del avión, archivo de ajustes) dentro de la carpeta de PicaSim, comprobando que no se salen."""
    base = os.path.realpath(base or user_dir())
    if not re.fullmatch(r"Mech3D_[A-Za-z0-9_\-]{1,60}", folder):
        raise PicaError("Nombre de carpeta no válido.")
    a, s = os.path.join(base, "UserData", "Aeroplanes"), os.path.join(base, "UserSettings", "Aeroplane")
    for q in (os.path.join(base, "UserData"), a, os.path.join(base, "UserSettings"), s):
        if os.path.islink(q) or os.path.exists(q) and not os.path.isdir(q):
            raise PicaError("Las carpetas de PicaSim no son carpetas normales: copia el avión a mano con el ZIP.")
    return os.path.join(a, folder), os.path.join(s, folder + ".xml")


def status(folder, base=None):
    """'free' (no existe), 'ours' (lo hizo Mech3D: se puede reemplazar) o 'foreign' (es de otro: no se toca)."""
    p, x = paths(folder, base)
    ep, ex = os.path.lexists(p), os.path.lexists(x)
    if not ep and not ex:
        return "free"
    return "ours" if (not ep or _ours(p)) and (not ex or _ours_xml(x)) else "foreign"


def free_name(folder, base=None):
    """El siguiente nombre libre: Mech3D_Avion_2, _3…"""
    root = re.sub(r"_\d{1,3}$", "", folder)[:55]
    for i in range(2, 200):
        if status(f"{root}_{i}", base) == "free":
            return f"{root}_{i}"
    raise PicaError("Hay demasiados aviones con ese nombre: cambia el nombre del avión.")


def install(pk, base=None, replace=False):
    """Copia el avión a la carpeta de PicaSim. Sólo reemplaza lo que lleva nuestra marca, y sólo si replace. → dict con el resultado."""
    import shutil
    import tempfile
    base = base or user_dir()
    p, x = paths(pk.folder, base)
    s = status(pk.folder, base)
    if s == "foreign":
        raise PicaError("Ya hay un avión con ese nombre que no hizo Mech3D: no se toca. Guárdalo con otro nombre.")
    if s == "ours" and not replace:
        raise PicaError("Ya existe: elige «Reemplazar» o «Guardar como otro».")
    for n in pk.files:
        if not re.fullmatch(r"[A-Za-z0-9_\-]+\.[a-zA-Z0-9]+", n):
            raise PicaError("Archivo con nombre no válido.")
    os.makedirs(os.path.dirname(p), exist_ok=True)
    os.makedirs(os.path.dirname(x), exist_ok=True)
    paths(pk.folder, base)                                      # otra vez, ya con las carpetas creadas
    tmp = tempfile.mkdtemp(prefix=".mech3d_", dir=os.path.dirname(p))
    old = None
    try:
        for n, data in pk.files.items():
            with open(os.path.join(tmp, n), "wb") as f:
                f.write(data)
        os.chmod(tmp, 0o755)
        if os.path.lexists(p):
            if not _ours(p):                                    # pudo cambiar mientras tanto
                raise PicaError("Esa carpeta ya no lleva la marca de Mech3D: no se toca.")
            old = tempfile.mkdtemp(prefix=".mech3d_viejo_", dir=os.path.dirname(p))
            extra = [n for n in os.listdir(p) if n not in pk.files and not re.fullmatch(r"Perfil_[A-Za-z0-9_]+\.xml", n)]
            os.rename(p, os.path.join(old, "v"))
            for n in extra:                                     # lo que el usuario haya añadido a mano se conserva
                os.rename(os.path.join(old, "v", n), os.path.join(tmp, n))
        os.rename(tmp, p)
        tmp = None
        y = x + ".mech3d_tmp"
        with open(y, "wb") as f:
            f.write(pk.settings)
        if os.path.lexists(x) and not _ours_xml(x):
            os.remove(y)
            raise PicaError("Ese archivo de ajustes no lo hizo Mech3D: no se toca.")
        os.replace(y, x)
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)
        if old:
            v = os.path.join(old, "v")
            if os.path.isdir(v) and not os.path.lexists(p):     # algo falló a medias: se devuelve lo que había
                os.rename(v, p)
            shutil.rmtree(old, ignore_errors=True)
    return {"folder": pk.folder, "path": p, "settings": x, "replaced": s == "ours", "menu": pk.report["menu"]}


# ----------------------------------------------------------------------------------------------------------- abrir PicaSim
def find_program():
    """Ruta del programa PicaSim si está instalado en este PC (~/Applications/PicaSim, o MECH3D_PICASIM_APP), o None."""
    import glob
    e = os.environ.get("MECH3D_PICASIM_APP")
    L = [e] if e else sorted(glob.glob(os.path.expanduser("~/Applications/PicaSim/PicaSim-*.AppImage")), reverse=True)
    for q in L:
        if q and os.path.isfile(q) and os.access(q, os.X_OK):
            return q
    return None
