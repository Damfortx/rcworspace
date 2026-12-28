"""Pruebas del exportador a PicaSim (mech3d/picasim.py, app/picasim_api.py).

Uso (desde la raíz del proyecto, con .venv/bin/python):
    test_picasim.py fisica   [i/n | tipos…] [--kind print3d|foamboard] [--csv ARCHIVO]
    test_picasim.py vuelo    [i/n | tipos…] [--kind …]      simulación de 20 s sin tocar los mandos
    test_picasim.py doc CARPETA_DOCS                        atributos escritos = atributos que PicaSim documenta
    test_picasim.py instalar                                instalación segura (nombres hostiles, carpetas ajenas), en una carpeta temporal
    test_picasim.py api PUERTO                              rutas del servidor (arrancado con MECH3D_PICASIM_DIR)
    test_picasim.py pagina URL CARPETA_FOTOS                botón y diálogo con Chrome sin ventana
    test_picasim.py programa CARPETA_APP [i/n | tipos…] [--kind …] [--fotos DIR] [--segundos S] [--teclas …] carga cada avión en el PicaSim de verdad, fuera de pantalla, y lee su registro

«fisica» es una comprobación INDEPENDIENTE: sólo lee Aeroplane.xml, los perfiles y el modelo .ac, y rehace las cuentas de PicaSim 1.9.1
(masas en cajas, curva del perfil en 512 puntos, estela, mandos) sin usar nada de mech3d/picasim.py salvo para generar los archivos.
"""
import io
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
import zipfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, ROOT)
RHO, G, NU = 1.225, 9.81, 1.5e-5
ok = bad = 0


def chk(c, msg):
    global ok, bad
    if c:
        ok += 1
    else:
        bad += 1
        print("  ✗", msg, flush=True)
    return bool(c)


# =============================================================== lector independiente
def xml_root(txt):
    return ET.fromstring("<r>" + re.sub(r"(?s)<!--.*?-->|<\?.*?\?>", "", txt) + "</r>")


def v3(e, k, d=0.0):
    return np.array([float(e.get(k + a, d)) for a in "XYZ"])


def rot(v):
    """Rodrigues: vector eje·grados → matriz con los ejes en columnas."""
    a = math.radians(np.linalg.norm(v))
    if a < 1e-12:
        return np.eye(3)
    x, y, z = v / np.linalg.norm(v)
    c, s, o = math.cos(a), math.sin(a), 1 - math.cos(a)
    return np.array([[c + x * x * o, x * y * o - z * s, x * z * o + y * s], [y * x * o + z * s, c + y * y * o, y * z * o - x * s], [z * x * o - y * s, z * y * o + x * s, c + z * z * o]])


def smooth(t):
    t = min(max(t, 0), 1)
    return t * t * (3 - 2 * t)


class Curve:
    """AerofoilDefinition de PicaSim: puntos de la curva → tabla de 512 ángulos."""

    def __init__(self, txt):
        a = xml_root(txt).find("Aerofoil")
        g = lambda k, d: float(a.get(k, d))
        self.cd, self.cm, self.cmd, self.re, self.pw, self.mr = g("CDFlying", .006), g("CM0", 0), g("CMPerDeg", 0), g("refRe", 2e5), g("CDPower", -.15), g("minReFrac", .1)
        self.lp = g("liftPositionOffsetFractionForwards", .5)
        cl0, k, pa, pr, na, nr = g("CL0", 0), g("CLPerDeg", .1), g("positiveAttachedAngle", 9), g("positiveStallRange", 10), g("negativeAttachedAngle", -9), g("negativeStallRange", -10)
        bf, bl, bu = g("dragBucketFactor", .2), g("dragBucketLowerAngle", na), g("dragBucketUpperAngle", pa)
        P = [(160, -.1, 0, 1), (170, -cl0 / 4 - 1, -1, 1), (-180, -cl0 / 4, -1, 1), (-170, -cl0 / 4 + 1, -1, 1), (-160, .1, 0, 1), (-90, 0, 0, 1), (90, 0, 0, 1)]
        for a0, r in ((na, nr), (pa, pr)):
            for i in range(32):
                f = i / 31
                fl = .5 + .5 * math.cos(f * math.pi)
                P.append((a0 + f * r, cl0 + k * (a0 + f * r), fl, bf + (1 - bf) * (1 - fl)))
        for i in range(1, 31):
            x = na + i / 31 * (pa - na)
            P.append((x, cl0 + k * x, 1.0, smooth((abs(x - (bl + bu) / 2) - (bu - bl) / 2) / (.2 * (bu - bl))) * bf))
        P.sort()
        P = np.array(P)
        X = np.r_[P[:, 0], P[0, 0] + 360]
        q = np.arange(512) * 360 / 512
        q = np.where(q > 180, q - 360, q)
        q = np.where(q < X[0], q + 360, q)
        self.T = np.stack([np.interp(q, X, np.r_[P[:, i], P[0, i]]) for i in (1, 2, 3)], 1)

    def at(self, deg):
        x = (deg % 360) / (360 / 512)
        i = int(x)
        f = x - i
        return self.T[i % 512] * (1 - f) + self.T[(i + 1) % 512] * f


SLOPE = .1 * 180 / math.pi


class Plane:
    """El avión tal como lo entiende PicaSim, leído sólo de sus archivos."""

    def __init__(self, files):
        r = xml_root(files["Aeroplane.xml"].decode())
        self.dyn, self.gfx = r.find("Physics/Dynamics"), r.find("Graphics")
        self.wings, self.box = [], []
        A = r.find("Physics/Aerodynamics")
        cur = {}
        for w in A.findall("Wing"):
            assert not w.get("copy") and not w.get("mirror")
            q = {k: float(v) for k, v in w.attrib.items() if re.fullmatch(r"-?[\d.]+(e-?\d+)?", v)}
            f = w.get("aerofoil").split("/")[-1] + ".xml"
            if f not in cur:
                cur[f] = Curve(files[f].decode())
            R, p, e = rot(v3(w, "rotation")), v3(w, "position"), v3(w, "extents", 1.0)
            n = int(q.get("numSections", 1))
            q.update(name=w.get("name"), R=R, pos=p, ext=e, curve=cur[f], eng=w.get("washFromEngineName"), n=n,
                     sec=[p + R[:, 1] * e[1] * (i + .5) / n for i in range(n)],
                     wash=[(w.get(f"washFromWingName{i}"), float(w.get(f"washFromWingFraction{i}", 0))) for i in range(1, 5) if w.get(f"washFromWingName{i}")],
                     ch={i: float(w.get(f"controlPerChannel{i}", 0)) for i in range(7)}, ach={i: float(w.get(f"controlPerAbsChannel{i}", 0)) for i in range(7)},
                     ex={i: float(w.get(f"controlExpPerChannel{i}", 1)) for i in range(7)}, df={i: float(w.get(f"controlDifferentialPerChannel{i}", 0)) for i in range(7)})
            self.wings.append(q)
            self.box.append((max(q.get("mass", 1.0), 1e-8), p + R[:, 1] * e[1] / 2, R, np.abs(e), q["name"]))
        self.fus = [(v3(f, "position"), v3(f, "extents"), v3(f, "CD"), float(f.get("mass", 0)), rot(v3(f, "rotation"))) for f in A.findall("Fuselage")]
        for p, e, _, m, R in self.fus:
            self.box.append((max(m, 1e-8), p, R, e, "Fuselage"))
        for s in r.findall("Physics/Geometry/Shape"):
            self.box.append((max(float(s.get("mass", 0)), 1e-8), v3(s, "position"), rot(v3(s, "rotation")), v3(s, "extents"), s.get("name")))
        self.props, self.jets, self.wheels = A.findall("PropellerEngine"), A.findall("JetEngine"), r.findall("Physics/Wheels/Wheel")
        self.m, self.tq = sum(b[0] for b in self.box), {}
        self.cg = sum(b[0] * b[1] for b in self.box) / self.m
        I = np.zeros((3, 3))
        for m, p, R, e, _ in self.box:
            q = p - self.cg
            I += R @ np.diag([m * (e[1] ** 2 + e[2] ** 2) / 12, m * (e[0] ** 2 + e[2] ** 2) / 12, m * (e[0] ** 2 + e[1] ** 2) / 12]) @ R.T + m * (q @ q * np.eye(3) - np.outer(q, q))
        self.I = I

    def flap(self, w, st):
        """Grados del mando con las palancas st = {canal: −1…1} (Wing::UpdatePrePhysics)."""
        u = w.get("trimControl", 0.0)
        for i in range(7):
            x = st.get(i, 0.0)
            c = w["ch"][i] * x + w["ach"][i] * abs(x)
            u += c ** w["ex"][i] * (1 + w["df"][i]) if c > 0 else -((-c) ** w["ex"][i]) * (1 - w["df"][i])
        c = w.get("controlClamp", 1e9)
        return min(max(u, -c), c) * w.get("degreesPerControl", 0.0)

    def section(self, w, pos, air, de):
        c, b, C, R = w["ext"][0], abs(w["ext"][1]) / w["n"], w["curve"], w["R"]
        a = R.T @ air
        V2 = a @ a
        t = math.hypot(a[0], a[1])
        al = math.atan2(a[2], -t if a[0] > 0 else t)
        kf = 1 / (1 + V2 / w.get("controlHalfSpeed", 100.0) ** 2)
        E = w.get("flapFraction", 0.0)
        al += math.asin(E * math.sin(math.radians(de))) * kf
        be = math.atan2(abs(a[1]), abs(a[0]))
        ar0 = w.get("wingAspectRatio", 1.0)
        AR = (ar0 * c * math.cos(be) + c * math.sin(be)) ** 2 / (ar0 * c * c)
        k = 1 / (1 + SLOPE / (math.pi * AR))
        ks = min(max(k, .3), 1)
        cl, fly, td = C.at(math.degrees(al) * ks if abs(al) < math.pi / 2 else 180 + (math.degrees(al) % 360 - 180) * ks)
        cl *= k / ks
        f = abs(fly)
        CL = f * cl + (1 - f) * 1.1 / (1 + 1 / AR) * math.sin(2 * al) + w.get("CLPerDegree", 0) * min(max(de, -60), 60) * kf * (1 - .7 * (1 - f))
        re = max(math.sqrt(V2) * c / NU / C.re, C.mr) ** C.pw
        A_ = AR if AR > 1 else 1 / AR
        cam = math.radians(de) * (1 - (2 * E - 1) ** 2) / math.radians(90)
        cds = 2 - .82 * (1 - math.exp(-17 / A_)) + (cam if al > 0 else -cam)
        CD = (1 - td) * C.cd * re + td * (.1 + (cds - .1) * abs(math.sin(al))) + f * re * CL * CL / (math.pi * AR * w.get("wingSpanEfficiency", .9)) \
            + f * re * w.get("CDPerDegree", 0) * 45 * (1 - math.cos(math.radians(de)))
        CM = (C.cm + w.get("CMPerDegree", 0) * de + C.cmd * math.degrees(al)) * fly
        d = air / math.sqrt(V2)
        r = np.cross(R[:, 2], d)
        r /= np.linalg.norm(r)
        l = np.cross(d, r) * (-1 if a[0] > 0 else 1)
        S = c * b * .5 * RHO * V2
        F = S * (CL * l + CD * d)
        P = pos + R[:, 0] * (fly * C.lp * c / 2 if fly > 0 else 0)
        return F, np.cross(P - self.cg, F) - CM * S * c * np.cross(d, l), (2 / math.pi) * CL / AR * a[0] * l, fly

    def forces(self, vel, om=np.zeros(3), st={}, thrust=0.0):
        """Fuerza y momento sobre el CG en ejes del avión. vel, om: velocidad y giro del avión en sus propios ejes."""
        F, M, W, fly, self.Mx = np.zeros(3), np.zeros(3), {}, [], 0.0
        todo = list(self.wings)
        while todo:
            nxt = []
            for w in todo:
                if any(n not in W for n, _ in w["wash"]):
                    nxt.append(w)
                    continue
                de, ws = self.flap(w, st), np.zeros(3)
                for p in w["sec"]:
                    q = p + w["R"][:, 0] * w["ext"][0] / 2             # PicaSim mide la velocidad en el borde de ataque
                    air = -(vel + np.cross(om, q - self.cg)) + sum((f * W[n] for n, f in w["wash"]), np.zeros(3))
                    f, m, wa, fl = self.section(w, p, air, de)
                    F, M, ws = F + f, M + m, ws + wa / w["n"]
                    self.Mx += m[1] - (p + w["R"][:, 0] * w["ext"][0] / 4 - self.cg)[2] * f[0]      # cabeceo sin el brazo vertical
                    fly.append(fl)
                W[w["name"]] = ws
            assert len(nxt) < len(todo), "estelas en bucle"
            todo = nxt
        for p, e, cd, _, R in self.fus:
            a = R.T @ -vel
            F = F + R @ (.5 * RHO * a * np.abs(a) * cd * np.array([e[1] * e[2], e[0] * e[2], e[0] * e[1]]))
        for w in self.wheels:
            F = F - .5 * RHO * float(w.get("unretractedDrag", 0)) * vel * np.abs(vel)
        E = self.props + self.jets
        for e in E if thrust else ():
            t = rot(v3(e, "rotation"))[:, 0] * thrust / len(E)
            F, M = F + t, M + np.cross(v3(e, "position") - self.cg, t)
            if e.tag == "PropellerEngine":                      # par de reacción de la hélice
                k = (e.get("name"), round(thrust, 4))
                if k not in self.tq:
                    self.tq[k] = math.copysign(pl_torque(e, thrust / len(E), np.linalg.norm(vel)), float(e.get("maxRPM")))
                M = M - self.tq[k] * t / max(np.linalg.norm(t), 1e-9)
        self.fly = min(fly)
        return F, M

    def polar(self, V, al, **k):
        """Con incidencia al (grados): sustentación, resistencia y momento de cabeceo (morro arriba +) en el CG."""
        a = math.radians(al)
        F, M = self.forces(V * np.array([math.cos(a), 0, -math.sin(a)]), **k)
        return F[2] * math.cos(a) + F[0] * math.sin(a), F[2] * math.sin(a) - F[0] * math.cos(a), -M[1]


def ac_model(txt):
    """Objetos del .ac: {nombre: (vértices, caras)} y los límites que pone el lector de PicaSim."""
    L = txt.split("\n")
    assert L[0].startswith("AC3D") and max(map(len, L)) < 250
    out, i, name, V, mats, kids, n = {}, 1, None, None, 0, 0, 0
    while i < len(L) and L[i]:
        t = L[i].split()
        if t[0] == "MATERIAL":
            mats += 1
            assert len(re.findall(r'"[^"]*"|\S+', L[i])) == 22, "MATERIAL necesita 22 datos"
        elif t[0] == "kids" and name is None:
            kids = int(t[1])
        elif t[0] == "name":
            name = t[1].strip('"')
        elif t[0] == "numvert":
            V = np.array([[float(x) for x in q.split()] for q in L[i + 1:i + 1 + int(t[1])]])
            i += int(t[1])
        elif t[0] == "numsurf":
            F, k = [], int(t[1])
            for _ in range(k):
                assert L[i + 1].startswith("SURF") and L[i + 2] == "mat 0" and L[i + 3].startswith("refs")
                r = int(L[i + 3].split()[1])
                q = [L[i + 4 + j].split() for j in range(r)]
                F.append([int(x[0]) for x in q])
                assert all(-1e-6 <= float(x[1]) <= 1 + 1e-6 and -1e-6 <= float(x[2]) <= 1 + 1e-6 for x in q), "uv fuera de la textura"
                i += 3 + r
            out.setdefault(name, []).append((V, F))
            assert k <= 3000 and max(max(f) for f in F) < len(V)
            n += 1
        i += 1
    assert n == kids and mats >= 1, "faltan objetos"
    return out


# =============================================================== comprobaciones
def designs(sel):
    """[(tipo, diseño)] de los tipos pedidos (nombres o «i/n»)."""
    D = os.path.join(HERE, "designs")
    N = sorted(f[:-5] for f in os.listdir(D) if f.endswith(".json"))
    m = next((re.fullmatch(r"(\d+)/(\d+)", s) for s in sel if "/" in s), None)
    if m:
        N = N[int(m[1]) - 1::int(m[2])]
    elif sel:
        N = [n for n in N if n in sel]
    for n in N:
        with open(os.path.join(D, n + ".json"), encoding="utf-8") as f:
            yield n, json.load(f)["designs"]["def"]


def model_checks(n, pl, files, d):
    """Modelo 3D: tamaño, normales hacia fuera, bisagras y sentido en que se mueve cada mando dibujado."""
    obj = ac_model(files["modelo.ac"].decode())
    # del modelo (x derecha, y arriba, z atrás) a los ejes de la física: ROTATE_90_X · ROTATE_270_Y de AeroplaneGraphics.cpp
    phys = lambda P: np.stack([-P[..., 2], -P[..., 0], P[..., 1]], -1)
    A = np.vstack([phys(V) for L in obj.values() for V, _ in L])
    span = float(pl.dyn.get("wingSpan"))
    chk(abs(np.ptp(A[:, 1]) - span) < .04 * span + .02, f"{n}: el modelo mide {np.ptp(A[:, 1]):.3f} m de lado a lado y la física {span:.3f}")
    chk(abs(A[:, 1].max() + A[:, 1].min()) < .01, f"{n}: modelo torcido")
    tri = sum(len(f) - 2 for L in obj.values() for _, F in L for f in F)
    vol = sum(float(phys(V)[f[0]] @ np.cross(phys(V)[f[i]], phys(V)[f[i + 1]])) for L in obj.values() for V, F in L for f in F for i in range(1, len(f) - 1)) / 6
    chk(vol > 0, f"{n}: caras del revés (volumen {vol})")
    W = {w["name"]: w for w in pl.wings}
    moved, worst, seen = 0, 0.0, set()
    for c in pl.gfx.findall("ControlSurface"):
        nm, src = c.get("name"), c.get("source")
        if not chk(nm in obj, f"{n}: el modelo no tiene «{nm}»"):
            continue
        P = np.vstack([V for V, _ in obj[nm]])
        h1, h2 = v3(c, "hingePoint1"), v3(c, "hingePoint2")
        ax = (h2 - h1) / np.linalg.norm(h2 - h1)
        off = np.linalg.norm(np.cross(P - h1, ax), axis=1)
        if src not in W:
            eng = {e.get("name"): e for e in pl.props}
            chk(src in eng, f"{n}: «{nm}» sigue a «{src}», que no existe")
            chk(np.linalg.norm(phys(h1) - v3(eng[src], "position")) < .002 and abs(off.max() - float(eng[src].get("radius"))) < .1 * float(eng[src].get("radius")), f"{n}: hélice descentrada")
            continue
        w = W[src]
        seen.add(src.split("_")[0] + src.split("_")[1][:1])
        a = math.radians(10) * float(c.get("angleMultiplier"))
        Q = P + (P - h1 - np.outer((P - h1) @ ax, ax)) * (math.cos(a) - 1) + np.cross(ax, P - h1) * math.sin(a)
        far = off > .7 * off.max()                              # el borde de fuga
        dz = float((phys(Q) - phys(P))[far].mean(0) @ w["R"][:, 2])
        spoiler = w.get("flapFraction", 0) == 0
        chk(dz > 0 if spoiler else dz < 0, f"{n}: «{nm}» se dibuja al revés de como empuja")
        front = float(np.sort(off)[:max(2, len(off) // 12)].mean())    # el borde delantero toca la bisagra
        worst = max(worst, front)
        chk(front < .008, f"{n}: la bisagra de «{nm}» está a {1000 * front:.1f} mm de su borde")
        # el objeto dibujado está donde el paño que lo mueve (mismo lado, dentro de su cuerda)
        chk(np.linalg.norm(phys(P).mean(0) - (w["pos"] + w["R"][:, 1] * w["ext"][1] / 2)) < .75 * span, f"{n}: «{nm}» lejos de «{src}»")
        if abs(phys(P)[:, 1].mean()) > .02:
            chk(phys(P)[:, 1].mean() * (w["pos"] + w["R"][:, 1] * w["ext"][1] / 2)[1] > 0, f"{n}: «{nm}» sigue al paño del otro lado")
        moved += 1
    ctl = {w["name"] for w in pl.wings if w.get("degreesPerControl")}
    chk(moved > 0 or not ctl, f"{n}: ningún mando dibujado se mueve")
    return tri, worst


def physics_checks(n, raw, kind, csv=None):
    from mech3d import aircraft as ac, picasim as ps
    d = ac.normalize_design(raw)
    st = ac.flight_stats(d)
    pk = ps.export(raw, kind)
    pl = Plane(pk.files)
    mac = st.get("mac_ref") or st["mac"]
    V = 1.55 * st["stall_kmh"] / 3.6
    m, cgx, cgy = pl.m * 1000, -pl.cg[0] * 1000, pl.cg[1] * 1000
    chk(abs(m - d["mass"]["target_g"]) < .5, f"{n}: masa {m:.1f} g, taller {d['mass']['target_g']}")
    chk(abs(cgx - st["cg_x"]) < .5 and abs(cgy) < .5, f"{n}: CG {cgx:.1f}, {cgy:.2f} mm, taller {st['cg_x']}")
    # punto neutro: con los mandos quietos, donde el momento no cambia con la incidencia
    r = pk.report["trim"]
    al0 = r["alpha_deg"] if r else 4.0
    # (el del taller no cuenta la altura de las alas sobre el CG; el margen «real», que sí la cuenta, va en la columna `margen`)
    L1, D1, M1 = pl.polar(V, al0 - .5)
    X1 = -pl.Mx
    L2, D2, M2 = pl.polar(V, al0 + .5)
    np_x = cgx + (X1 + pl.Mx) / (L2 - L1) * 1000 * math.cos(math.radians(al0))
    np_all = cgx - (M2 - M1) / (L2 - L1) * 1000
    e = (np_x - st["np_x"]) / mac
    chk(abs(e) < .035, f"{n}: punto neutro {np_x:.1f} mm, taller {st['np_x']:.1f} ({100 * e:+.1f} % de la cuerda)")
    chk((M2 - M1) < 0, f"{n}: inestable en cabeceo")
    a3 = (L2 - L1) / math.radians(1) / (.5 * RHO * V * V)
    # trimado
    Lt, Dt, Mt = pl.polar(V, al0, thrust=r["thrust_n"] if r else 0)
    W = pl.m * G
    if r:
        chk(abs(Lt - W) < .03 * W and abs(Mt) < .012 * W * mac / 1000, f"{n}: sin trimar: L/W {Lt / W:.3f}, M {Mt:.4f} N·m")
    # pérdida
    best = 0
    for a in np.arange(4, 26, .5):
        best = max(best, pl.polar(10.0, a)[0])
    Vs = 10 * math.sqrt(W / best) * 3.6
    # (aquí toda el ala da su máximo a la vez y nadie sujeta el morro: se compara con la cuenta corta; «Datos de vuelo» avisa antes, en cuanto cede la primera zona)
    V1 = 3.6 * math.sqrt(2 * W / (RHO * st["s_total_dm2"] / 100 * (1.0 if d["wing"].get("shape") == "delta" or st["layout"] in ("canard", "tailless") else 1.2)))
    chk(abs(Vs / V1 - 1) < .16, f"{n}: pérdida {Vs:.1f} km/h, cuenta corta {V1:.1f}")
    chk(st["stall_kmh"] > .95 * Vs, f"{n}: «Datos de vuelo» dice {st['stall_kmh']} km/h y el simulador cae antes, a {Vs:.1f}")
    # sentido de los mandos (convenio de PicaSim: alerón + derecha, elevador + morro abajo, timón + derecha)
    al = math.radians(al0)
    v = V * np.array([math.cos(al), 0, -math.sin(al)])
    M0 = pl.forces(v)[1]
    has = lambda i: any(w["ch"][i] for w in pl.wings)
    R = {i: pl.forces(v, st={i: .5})[1] - M0 for i in (0, 1, 2, 6) if has(i)}
    chk(has(0) or has(2), f"{n}: sin mando para girar")
    if has(0):
        chk(R[0][0] > 0, f"{n}: palanca a la derecha no alabea a la derecha")
        chk(pl.forces(v, st={0: -.5})[1][0] - M0[0] < 0, f"{n}: palanca a la izquierda no alabea a la izquierda")
    if has(1):
        chk(R[1][1] > 0, f"{n}: palanca adelante no baja el morro")
        chk(pl.forces(v, st={1: -.5})[1][1] - M0[1] < 0, f"{n}: palanca atrás no sube el morro")
    if has(2):
        chk(R[2][2] < 0, f"{n}: timón a la derecha no guiña a la derecha")
    if has(6):
        chk(abs(pl.flap(next(w for w in pl.wings if w["ch"][6]), {6: -1.0}) - pl.flap(next(w for w in pl.wings if w["ch"][6]), {})) < 1e-3, f"{n}: el flap sube con la palanca al otro lado")
    # estabilidad de dirección y de alabeo: viento lateral desde la izquierda (el avión se mueve hacia +y)
    b = math.radians(4)
    Mb = pl.forces(V * np.array([math.cos(al) * math.cos(b), math.sin(b), -math.sin(al) * math.cos(b)]))[1] - M0
    span = float(pl.dyn.get("wingSpan"))
    q = .5 * RHO * V * V
    Sw = st["s_total_dm2"] / 100
    cnb, clb = Mb[2] / (q * Sw * span * b), -Mb[0] / (q * Sw * span * b)
    chk(cnb > .015, f"{n}: poca estabilidad de dirección (Cnβ {cnb:.3f})")
    # inercias: radios de giro razonables para un avión (fracción de envergadura o largo)
    kx, ky, kz = (math.sqrt(pl.I[i, i] / pl.m) for i in range(3))
    chk(.10 < 2 * kx / span < .5, f"{n}: radio de giro en alabeo raro: {2 * kx / span:.2f} b/2")
    X = [p[0] for _, p, _, _, _ in pl.box]
    chk(.12 < 2 * ky / max(np.ptp(X), .1) < .80, f"{n}: radio de giro en cabeceo raro: {2 * ky / max(np.ptp(X), .1):.2f}")
    lim = .06 if raw.get("radio") else .02                       # (con «radio», un servo suelto en media cola descuadra un poco: hasta 5 % en los reactores)
    chk(abs(pl.I[0, 1]) < lim * pl.I[0, 0] and abs(pl.I[1, 2]) < lim * pl.I[0, 0], f"{n}: inercias asimétricas")
    tri, hinge = model_checks(n, pl, pk.files, d)
    lo = 600 if d.get("type") == "flying_wing" else 2500
    chk(lo <= tri <= 30000, f"{n}: {tri} triángulos")
    chk(max(len(x) for x in pk.files) < 40 and all(len(f"UserData/Aeroplanes/{pk.folder}/{x}") < 200 for x in pk.files), f"{n}: rutas largas")
    T = sum(pl_static(e) for e in pl.props) + sum(float(e.get("maxForce")) * -float(e.get("minSpeed")) / (float(e.get("maxSpeed")) - float(e.get("minSpeed"))) for e in pl.jets)
    chk(abs(T - pk.report["static_thrust_n"]) < .08 * max(T, 1), f"{n}: empuje {T:.1f} N, previsto {pk.report['static_thrust_n']}")
    if pl.props or pl.jets:
        chk(T > 1.6 * D2, f"{n}: el motor no puede con la resistencia ({T:.1f} N contra {D2:.1f} N)")
    row = dict(tipo=n, kind=kind, masa=round(m, 1), cg=round(cgx, 2), cg_t=st["cg_x"], np=round(np_x, 1), np_t=st["np_x"], np_err_pct=round(100 * e, 2), margen=round((np_all - cgx) / mac, 3), margen_t=st.get("static_margin"),
               vs=round(Vs, 1), vs_t=st["stall_kmh"], LD=round((L1 + L2) / (D1 + D2), 1), T_W=round(T / W, 2), cnb=round(cnb, 3), clb=round(clb, 3), Ixx=round(pl.I[0, 0] * 1e3, 2), Iyy=round(pl.I[1, 1] * 1e3, 2),
               Izz=round(pl.I[2, 2] * 1e3, 2), tri=tri, bisagra_mm=round(1000 * hinge, 1), trim=(r or {}).get("elevator_deg"), clA=round(a3 / Sw, 2), z_cg=round(pl.cg[2] * 1000, 1))
    return row


def pl_static(e):
    """Empuje estático de una hélice, girando a las vueltas donde se igualan motor y aire (PropellerEngine.cpp)."""
    g = lambda k, d=0.0: float(e.get(k, d))
    R, c, W1, N = g("radius"), g("bladeChord"), abs(g("maxRPM")) * math.pi / 30, int(g("numRings", 4))

    def at(W):
        T = Q = 0
        for i in range(N):
            r = (i + .5) * R / N
            al = math.atan2(g("pitch"), 2 * math.pi * r)
            cl = g("CL0") + g("CLPerDegree") * math.degrees(al)
            cd = g("CD0") + cl * cl * g("CDInducedMultiplier") / (math.pi * R / c)
            s = min(max((math.degrees(al) - g("stallAngle")) / 5, 0), 1)
            cl, cd = cl * (1 - s) + s * 1.1 * math.sin(2 * al), cd * (1 - s) + s * abs(1.5 * math.sin(al))
            q = .5 * RHO * (W * r) ** 2 * c * R / N * g("numBlades")
            T, Q = T + q * cl, Q + q * cd * r
        return T, Q
    lo, hi = 0, W1
    for _ in range(50):
        W = (lo + hi) / 2
        lo, hi = (W, hi) if g("maxTorque") * 5 * (1 - W / W1) - g("frictionTorque") > at(W)[1] else (lo, W)
    return at(lo)[0]


def pl_torque(e, T, v):
    """Par de la hélice cuando da el empuje T volando a v (mismos elementos de pala)."""
    g = lambda k, d=0.0: float(e.get(k, d))
    R, c, N = g("radius"), g("bladeChord"), int(g("numRings", 4))

    def at(W):
        t = q = 0
        for i in range(N):
            r = (i + .5) * R / N
            f = -math.atan2(v, W * r)
            a = math.atan2(g("pitch"), 2 * math.pi * r) + f
            cl = g("CL0") + g("CLPerDegree") * math.degrees(a)
            cd = g("CD0") + cl * cl * g("CDInducedMultiplier") / (math.pi * R / c)
            s = min(max((abs(math.degrees(a)) - g("stallAngle")) / 5, 0), 1)
            cl, cd = cl * (1 - s) + s * 1.1 * math.sin(2 * a), cd * (1 - s) + s * abs(1.5 * math.sin(a))
            k = .5 * RHO * ((W * r) ** 2 + v * v) * c * R / N * g("numBlades")
            t, q = t + k * (cl * math.cos(f) + cd * math.sin(f)), q + k * r * (cd * math.cos(f) - cl * math.sin(f))
        return t, q
    lo, hi = 1.0, abs(g("maxRPM")) * math.pi / 30
    for _ in range(40):
        W = (lo + hi) / 2
        lo, hi = (W, hi) if at(W)[0] < T else (lo, W)
    return max(at(hi)[1], 0)


def fly(n, raw, kind, secs=20.0):
    """20 s sin tocar los mandos desde el vuelo trimado, con un empujón lateral y de cabeceo: ¿se va o se queda?"""
    from mech3d import aircraft as ac, picasim as ps
    d = ac.normalize_design(raw)
    st = ac.flight_stats(d)
    pk = ps.export(raw, kind)
    pl, r = Plane(pk.files), pk.report["trim"]
    if not chk(r, f"{n}: sin trimado"):
        return None
    V, al = r["speed_ms"], math.radians(r["alpha_deg"])
    I, Ii = pl.I, np.linalg.inv(pl.I)
    v, w, R = V * np.array([math.cos(al), 0, -math.sin(al)]), np.array([.15, .15, .0]), rot(np.degrees([0, -al, 0]))
    dt, hist, z = .01, [], 0.0
    for i in range(int(secs / dt)):
        F, M = pl.forces(v, w, thrust=r["thrust_n"] if pl.props or pl.jets else 0.0)
        g = R.T @ np.array([0, 0, -G])
        v = v + dt * (F / pl.m + g - np.cross(w, v))
        w = w + dt * Ii @ (M - np.cross(w, I @ w))
        R = R @ rot(np.degrees(w) * dt)
        z += dt * (R @ v)[2]
        if i % 20 == 0:
            U, _, Vt = np.linalg.svd(R)
            R = U @ Vt
            hist.append((i * dt, np.linalg.norm(v), math.degrees(math.atan2(-v[2], v[0])), math.degrees(math.atan2(R[2, 1], R[2, 2])), math.degrees(math.asin(min(max(R[2, 0], -1), 1))), z, pl.fly))
        if not np.isfinite(v).all() or np.linalg.norm(v) > 90 or abs(R[2, 2]) < .02 and i * dt < 4:
            break
    H = np.array(hist)
    T = H[-1, 0]
    late = H[H[:, 0] > 4]
    chk(T > secs - 1, f"{n}: se descontrola a los {T:.1f} s")
    chk(len(late) and np.ptp(late[:, 2]) < 9 and abs(late[:, 2].mean() - r["alpha_deg"]) < 5, f"{n}: la incidencia no se calma (varía {np.ptp(late[:, 2]) if len(late) else 99:.1f}°)")
    return dict(tipo=n, kind=kind, V0=V, Vfin=round(H[-1, 1], 1), Vmin=round(H[:, 1].min(), 1), Vmax=round(H[:, 1].max(), 1), alabeo_max=round(np.abs(H[:, 3]).max()), alabeo_5s=round(float(np.interp(5, H[:, 0], H[:, 3])), 1), dz=round(H[-1, 5], 1))


def table(rows, csv=None):
    if not rows:
        return
    K = list(rows[0])
    w = [max(len(str(k)), *(len(str(r[k])) for r in rows)) for k in K]
    for r in [dict(zip(K, K))] + rows:
        print("  ".join(str(r[k]).rjust(x) for k, x in zip(K, w)))
    if csv:
        with open(csv, "w", encoding="utf-8") as f:
            f.write(",".join(K) + "\n" + "".join(",".join(str(r[k]) for k in K) + "\n" for r in rows))


# =============================================================== documento oficial
def doc_check(folder, sel, kinds):
    """Todo atributo que escribimos está en docs/AeroplaneXML.md (con las mismas reglas que su check_aeroplane_doc.py)."""
    import importlib.util
    from pathlib import Path
    from mech3d import picasim as ps
    sp = importlib.util.spec_from_file_location("cad", os.path.join(folder, "check_aeroplane_doc.py"))
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    m.DOC = Path(folder) / "AeroplaneXML.md"
    doc, unused = m.documented()
    seen = {}
    for n, raw in designs(sel):
        for k in kinds:
            pk = ps.export(raw, k)
            for f, data in pk.files.items():
                if f.endswith(".xml"):
                    for e in xml_root(data.decode()).iter():
                        for a in e.attrib:
                            seen.setdefault(e.tag, {}).setdefault(a, set()).add(n)
    for tag, A in seen.items():
        for a, N in A.items():
            chk(tag in doc and a in doc[tag] and a not in unused, f"<{tag} {a}> no está en el documento o no se usa ({sorted(N)[:3]})")
    print({t: len(a) for t, a in seen.items()})


# =============================================================== instalación segura
def install_check():
    from mech3d import picasim as ps
    raw = next(designs(["trainer"]))[1]
    hostile = ["../../../etc/passwd", "..", ".", "", "   ", "/etc/cron.d/x", "a/b\\c", "C:\\Windows\\x", "con\x00nul\n<x>", "~root", "$(rm -rf ~)", "`id`;ls", "ñandú águila ✈", "x" * 500, "-rf", "Trainer.xml",
               "%2e%2e%2f", "\u202egnp.exe", "a\"b'c<&>--", "CON", "aux.txt", "....//....//"]
    with tempfile.TemporaryDirectory() as T:
        base = os.path.join(T, "pica")
        out = os.path.join(T, "fuera")
        os.makedirs(out)
        snap = lambda: sorted(os.path.relpath(os.path.join(a, f), T) for a, _, F in os.walk(T) for f in F)
        for h in hostile:
            pk = ps.export(raw, "print3d", name=h)
            chk(re.fullmatch(r"Mech3D_[A-Za-z0-9_\-]{1,40}", pk.folder), f"nombre {h[:30]!r} → {pk.folder}")
            r = ps.install(pk, base, replace=True)
            chk(os.path.realpath(r["path"]).startswith(os.path.join(os.path.realpath(base), "UserData", "Aeroplanes", "Mech3D_")), f"{h[:30]!r} se sale: {r['path']}")
            xml_root(pk.files["Aeroplane.xml"].decode()), xml_root(pk.settings.decode())      # el XML sigue siendo válido
            z = zipfile.ZipFile(io.BytesIO(ps.zip_bytes(pk)))
            chk(all(not x.startswith(("/", "..")) and ".." not in x.split("/") and "\\" not in x for x in z.namelist()), f"ZIP con rutas raras: {h[:30]!r}")
        chk(all(x.startswith("pica/UserData/Aeroplanes/Mech3D_") or x.startswith("pica/UserSettings/Aeroplane/Mech3D_") for x in snap()), "archivos fuera de su sitio")
        for bad_ in ("../x", "Mech3D_../x", "Mech3D_", "Mech3D_a/b", "/etc", "Otro", "Mech3D_a\n"):
            try:
                ps.paths(bad_, base)
                chk(False, f"paths acepta {bad_!r}")
            except ps.PicaError:
                chk(True, "")
        # carpeta ajena con nuestro mismo nombre
        pk = ps.export(raw, "print3d", name="Ajeno")
        p, x = ps.paths(pk.folder, base)
        os.makedirs(p)
        open(os.path.join(p, "Aeroplane.xml"), "w").write("del usuario")
        chk(ps.status(pk.folder, base) == "foreign", "no reconoce la carpeta ajena")
        for rep in (False, True):
            try:
                ps.install(pk, base, replace=rep)
                chk(False, "pisó una carpeta ajena")
            except ps.PicaError:
                pass
        chk(open(os.path.join(p, "Aeroplane.xml")).read() == "del usuario" and os.listdir(p) == ["Aeroplane.xml"] and not os.path.exists(x), "tocó la carpeta ajena")
        chk(ps.free_name(pk.folder, base) == "Mech3D_Ajeno_2", "nombre libre")
        # marca falsa, enlaces, ajustes ajenos
        open(os.path.join(p, ps.MARK), "w").write("{}")
        chk(ps.status(pk.folder, base) == "foreign", "se cree una marca vacía")
        open(os.path.join(p, ps.MARK), "w").write("[1,2")
        chk(ps.status(pk.folder, base) == "foreign", "se cree una marca rota")
        q = ps.export(raw, "print3d", name="Enlace")
        p2, x2 = ps.paths(q.folder, base)
        ps_dir = os.path.join(out, "destino")
        os.makedirs(ps_dir)
        open(os.path.join(ps_dir, ps.MARK), "w").write(json.dumps({"app": ps.APP}))
        open(os.path.join(ps_dir, "valioso.txt"), "w").write("no tocar")
        os.symlink(ps_dir, p2)
        chk(ps.status(q.folder, base) == "foreign", "sigue un enlace")
        try:
            ps.install(q, base, replace=True)
            chk(False, "instaló a través de un enlace")
        except ps.PicaError:
            chk(sorted(os.listdir(ps_dir)) == sorted([ps.MARK, "valioso.txt"]), "tocó el destino del enlace")
        s = ps.export(raw, "print3d", name="Ajustes")
        _, x3 = ps.paths(s.folder, base)
        open(x3, "w").write("<AeroplaneSettings mTitle='mio'/>")
        try:
            ps.install(s, base, replace=True)
            chk(False, "pisó unos ajustes ajenos")
        except ps.PicaError:
            chk(open(x3).read() == "<AeroplaneSettings mTitle='mio'/>" and not os.path.exists(ps.paths(s.folder, base)[0]), "tocó los ajustes ajenos")
        # reemplazar lo nuestro: pide permiso, conserva lo añadido a mano, no deja restos
        a = ps.export(raw, "print3d", name="Propio")
        r = ps.install(a, base)
        open(os.path.join(r["path"], "notas_mias.txt"), "w").write("hola")
        try:
            ps.install(a, base)
            chk(False, "reemplaza sin permiso")
        except ps.PicaError:
            chk(True, "")
        r = ps.install(ps.export(raw, "foamboard", name="Propio"), base, replace=True)
        chk(r["replaced"] and open(os.path.join(r["path"], "notas_mias.txt")).read() == "hola" and "foamboard" in open(os.path.join(r["path"], ps.MARK)).read(), "reemplazo mal hecho")
        left = [f for a_, D, F in os.walk(base) for f in D + F if "mech3d_" in f and f.startswith(".") or f.endswith("mech3d_tmp")]
        chk(not left, f"restos: {left}")
        # UserData es un enlace
        b2 = os.path.join(T, "pica2")
        os.makedirs(b2)
        os.symlink(out, os.path.join(b2, "UserData"))
        try:
            ps.install(a, b2)
            chk(False, "instaló con UserData enlazado")
        except ps.PicaError:
            chk(True, "")
        # settings.xml y el resto de la carpeta del usuario no cambian
        open(os.path.join(base, "UserSettings", "settings.xml"), "w").write("radio del usuario")
        ps.install(a, base, replace=True)
        chk(open(os.path.join(base, "UserSettings", "settings.xml")).read() == "radio del usuario", "tocó settings.xml")


# =============================================================== rutas del servidor
def api_check(port):
    import urllib.error
    import urllib.request
    raw = next(designs(["trainer"]))[1]

    def post(path, body, head=None, host="127.0.0.1"):
        q = urllib.request.Request(f"http://{host}:{port}/api/plane/picasim/{path}", json.dumps(body).encode(), {"Content-Type": "application/json", **(head or {})})
        try:
            with urllib.request.urlopen(q, timeout=120) as r:
                return r.status, r.read(), r.headers
        except urllib.error.HTTPError as e:
            return e.code, e.read(), e.headers
    base = os.environ["MECH3D_PICASIM_DIR"]
    c, b, h = post("zip", {"design": raw, "kind": "print3d"})
    z = zipfile.ZipFile(io.BytesIO(b)) if c == 200 else None
    chk(c == 200 and any(x.endswith("/Aeroplane.xml") for x in z.namelist()) and "LEEME.txt" in z.namelist(), f"zip: {c} {b[:200]!r}")
    nm = "Prueba " + str(int(time.time()))
    D = {"design": dict(raw, name=nm), "kind": "foamboard"}
    c, b, _ = post("check", D)
    j = json.loads(b)
    chk(c == 200 and j["local"] and j["status"] == "free" and j["dir"] == base, f"check: {c} {b[:300]!r}")
    c, b, _ = post("install", D)
    j = json.loads(b)
    chk(c == 200 and os.path.isfile(os.path.join(j["path"], "Aeroplane.xml")) and j["path"].startswith(os.path.realpath(base)), f"install: {c} {b[:300]!r}")
    c, b, _ = post("install", D)
    chk(c == 409 and json.loads(b)["detail"]["status"] == "ours", f"segunda vez debe preguntar: {c} {b[:200]!r}")
    c, b, _ = post("install", dict(D, mode="replace"))
    chk(c == 200 and json.loads(b)["replaced"], f"reemplazar: {c}")
    c, b, _ = post("install", dict(D, mode="new"))
    chk(c == 200 and json.loads(b)["folder"].endswith("_2"), f"guardar como otro: {c} {b[:200]!r}")
    for head in ({"X-Forwarded-For": "8.8.8.8"}, {"Host": "malo.example"}, {"Origin": "http://malo.example"}, {"Sec-Fetch-Site": "cross-site"}, {"Origin": "null"}):
        c, b, _ = post("install", dict(D, mode="replace"), head)
        chk(c == 403, f"install con {head}: {c}")
        c, b, _ = post("open", {}, head)
        chk(c == 403, f"open con {head}: {c}")
    import socket
    for q in (dict(D, design="x"), dict(D, kind="../x"), {"design": []}, {}):
        c, b, _ = post("install", q)
        chk(c == 400, f"petición rara {str(q)[:40]}: {c}")
    c, b, _ = post("install", {"design": dict(raw, name="../../../../tmp/malo"), "kind": "print3d", "mode": "replace"})
    chk(c == 200 and json.loads(b)["path"].startswith(os.path.realpath(base)), f"nombre hostil: {c}")
    ip = next((a[4][0] for a in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET) if not a[4][0].startswith("127.")), None)
    if ip:
        try:
            c, _, _ = post("install", D, host=ip)
            chk(c == 403, f"install desde {ip}: {c}")
        except OSError:
            pass                                                # el servidor sólo escucha en este PC: aún mejor


def page_check(url, shots):
    """La página con Chrome sin ventana: botón, diálogo, instalar, reemplazar, guardar como otro, ZIP. (Nunca pulsa «Abrir PicaSim».)"""
    from ui_cdp import Page
    os.makedirs(shots, exist_ok=True)
    p = Page(url, 1280, 800, cport=9463)
    S = lambda n: p.shot(os.path.join(shots, n + ".png"))
    st = lambda: p.js("return window.picasim.state()")
    name = "Prueba página " + str(int(time.time()) % 100000)
    try:
        chk(p.wait("!!window.picasim && !!document.querySelector('#b-picasim')", 20), "sin botón de PicaSim")
        p.key("Escape")
        for kind in ("print3d", "foamboard"):
            with open(os.path.join(HERE, "designs", "biplane.json"), encoding="utf-8") as f:
                d = dict(json.load(f)["designs"]["def"], name=f"{name} {kind[:5]}", build={"method": kind})
            p.js(f"window.plane.load({json.dumps(d)}); return 1")
            p.settle()
            time.sleep(1.5)
            for g in p.js("return [...document.querySelectorAll('dialog[open]')].map(x => x.id)"):
                p.key("Escape")
            r = p.js("const r = document.querySelector('#b-picasim').getBoundingClientRect(); return [r.width, r.height, r.right]")
            chk(r[0] > 30 and r[2] <= 1280, f"botón fuera de la pantalla: {r}")
            S(kind + "_boton")
            p.click("#b-picasim")
            chk(p.wait("!!document.querySelector('#pica [data-pica=install]')", 20), f"{kind}: no ofrece instalar: {st()}")
            chk(p.js("return document.querySelectorAll('#pica ol li').length") == 3, "tres líneas de explicación")
            chk("aproximada" in p.js("return document.querySelector('#pica').textContent"), "no avisa de que es aproximado")
            chk(p.js("return [...document.querySelectorAll('#pica button')].every(b => b.getBoundingClientRect().height >= 40)"), "botones pequeños")
            S(kind + "_1_pregunta")
            p.click("#pica [data-pica=install]")
            chk(p.wait("['done','error'].includes(window.picasim.state().stage)", 90) and st()["stage"] == "done", f"{kind}: {st()}")
            chk(st()["result"]["report"]["kind"] == kind and "User" in p.js("return document.querySelector('#pica .pica-where').textContent"), f"{kind}: resultado raro")
            S(kind + "_2_listo")
            p.click("#pica .pica-btns [data-pica=close]")
            chk(p.wait("!document.querySelector('#pica').open", 5), "no se cierra")
        p.click("#b-picasim")
        chk(p.wait("!!document.querySelector('#pica [data-pica=replace]')", 20) and p.js("return !!document.querySelector('#pica [data-pica=new]')"), "no pregunta Reemplazar / Guardar como otro")
        S("3_ya_existe")
        p.click("#pica [data-pica=new]")
        chk(p.wait("window.picasim.state().stage === 'done'", 90) and st()["result"]["folder"].endswith("_2"), f"guardar como otro: {st()}")
        p.click("#pica .pica-btns [data-pica=close]")
        p.click("#b-picasim")
        p.wait("!!document.querySelector('#pica [data-pica=replace]')", 20)
        p.click("#pica [data-pica=replace]")
        chk(p.wait("window.picasim.state().stage === 'done'", 90) and st()["result"]["replaced"], "reemplazar")
        p.click("#pica .pica-btns [data-pica=close]")
        p.click("#b-picasim")
        p.wait("!!document.querySelector('#pica [data-pica=zip]')", 20)
        p.click("#pica [data-pica=zip]")
        chk(p.wait("window.picasim.state().stage === 'zip'", 90), f"zip: {st()}")
        S("4_zip")
        p.key("Escape")
        chk(p.wait("!document.querySelector('#pica').open", 5), "Esc no cierra")
        for w in (1024, 777):
            p.size(w, 760)
            time.sleep(.6)
            r = p.js("const r = document.querySelector('#b-picasim').getBoundingClientRect(); return [r.left, r.right, r.height, document.documentElement.scrollWidth]")
            chk(r[0] >= 0 and r[1] <= w and r[3] <= w + 1, f"a {w} px el botón no se ve: {r}")
            S(f"5_ancho_{w}")
        chk(not p.errors, f"errores en la consola: {p.errors[:3]}")
        chk(not [x for x in p.failed if "picasim" in x], f"peticiones fallidas: {p.failed[:3]}")
    finally:
        p.p.terminate()


# =============================================================== el programa de verdad
SHIM = r"""
// Sólo para pruebas: guarda en PPM cada cuadro que PicaSim termina (al intercambiar los búferes), uno cada SHOT_MS.
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
typedef void* (*ds)(void*,const char*);
static ds real_dlsym(void){static ds r; if(!r) r=(ds)dlvsym(RTLD_NEXT,"dlsym","GLIBC_2.34"); return r;}
static double now(){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return t.tv_sec*1e3+t.tv_nsec/1e6;}
static void shot(void){
  static double last; static int n; const char*d=getenv("SHOT_DIR"); double gap=getenv("SHOT_MS")?atof(getenv("SHOT_MS")):1000;
  if(!d||now()-last<gap) return; last=now();
  static void*gl; if(!gl) gl=dlopen("libGL.so.1",RTLD_LAZY); ds S=real_dlsym();
  void(*geti)(unsigned,int*)=S(gl,"glGetIntegerv"); void(*ps)(unsigned,int)=S(gl,"glPixelStorei"); void(*rd)(int,int,int,int,unsigned,unsigned,void*)=S(gl,"glReadPixels");
  int v[4]={0};geti(0x0BA2,v); if(v[2]<640) return; int pk;geti(0x0D05,&pk);ps(0x0D05,1);
  unsigned char*b=malloc(v[2]*v[3]*3);rd(0,0,v[2],v[3],0x1907,0x1401,b);ps(0x0D05,pk);
  char f[512];snprintf(f,512,"%s/f%03d.ppm",d,n++);FILE*o=fopen(f,"wb");
  if(o){fprintf(o,"P6\n%d %d\n255\n",v[2],v[3]);for(int y=v[3]-1;y>=0;y--)fwrite(b+y*v[2]*3,1,v[2]*3,o);fclose(o);}free(b);}
#include <link.h>
static int base_cb(struct dl_phdr_info*i,size_t z,void*u){*(unsigned long*)u=i->dlpi_addr;return 1;}
// teclas: KEYS="ms:código:estado,…" desde que el bucle del juego va fluido (KEY_OFF = desplazamiento de SDL_SendKeyboardKey en el programa)
static void keys(void){
  static double prev,t0; static int calm; static const char*k; static int init; double t=now();
  if(!init){init=1;k=getenv("KEYS");}
  if(!t0){calm=(t-prev<60)?calm+1:0;prev=t;if(calm>45)t0=t;return;}
  static int (*send)(unsigned char,int);
  if(!send){unsigned long b=0;dl_iterate_phdr(base_cb,&b);const char*o=getenv("KEY_OFF");if(!o)return;send=(void*)(b+strtoul(o,0,16));}
  while(k&&*k){int ms,c,st,n=0;if(sscanf(k,"%d:%d:%d%n",&ms,&c,&st,&n)<3){k=0;break;}if(t-t0<ms)break;send(st,c);k+=n;if(*k==',')k++;}
}
static unsigned (*eswap)(void*,void*);
static unsigned my_eswap(void*d,void*s){keys();shot();return eswap(d,s);}
void* dlsym(void*h,const char*n){void*p=real_dlsym()(h,n); if(p&&!strcmp(n,"eglSwapBuffers")){eswap=p;return my_eswap;} return p;}
"""


def program_check(app, sel, kinds, photos=None, secs=24, keys="500:19:1,700:19:0", scenery="FlatlandPanoramic", gas=.75):
    """Carga cada avión en PicaSim fuera de pantalla, con datos propios (XDG_DATA_HOME), y devuelve su registro.
    app = AppImage extraído con --appimage-extract. photos: carpeta donde dejar lo que dibuja (hace falta gcc; teclas: P quita la pausa)."""
    import shutil
    from mech3d import picasim as ps
    exe, data = os.path.join(app, "usr/bin/PicaSim"), os.path.join(app, "usr/share/picasim/data")
    with tempfile.TemporaryDirectory(prefix="picasim_prueba_", dir=os.environ.get("TMPDIR")) as T:
        # `--plane` sólo lee SystemSettings/Aeroplane: una copia de la carpeta data hecha de enlaces, con esa carpeta de verdad
        run = os.path.join(T, "data")
        os.makedirs(os.path.join(run, "SystemSettings"))
        for x in os.listdir(data):
            if x != "SystemSettings":
                os.symlink(os.path.join(data, x), os.path.join(run, x))
        for x in os.listdir(os.path.join(data, "SystemSettings")):
            if x != "Aeroplane":
                os.symlink(os.path.join(data, "SystemSettings", x), os.path.join(run, "SystemSettings", x))
        shutil.copytree(os.path.join(data, "SystemSettings", "Aeroplane"), os.path.join(run, "SystemSettings", "Aeroplane"))
        base = os.path.join(T, "xdg", "Rowlhouse", "PicaSim")
        os.makedirs(os.path.join(base, "UserSettings"))
        env = dict(os.environ, XDG_DATA_HOME=os.path.join(T, "xdg"), SDL_VIDEODRIVER="offscreen", SDL_AUDIODRIVER="dummy", ALSOFT_DRIVERS="null", HOME=T)
        for k in ("DISPLAY", "WAYLAND_DISPLAY"):
            env.pop(k, None)
        cfg = os.path.join(base, "UserSettings", "settings.xml")

        def go(plane, t):
            p = subprocess.Popen(["nice", "-n", "15", exe, "--plane", plane, "--scenery", scenery], cwd=run, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            try:
                o, _ = p.communicate(timeout=t)
            except subprocess.TimeoutExpired:
                p.terminate()                                   # PicaSim lo toma como «salir» y cierra bien
                try:
                    o, _ = p.communicate(timeout=10)
                except subprocess.TimeoutExpired:
                    p.kill()
                    o, _ = p.communicate()
            return p.returncode, o.decode(errors="replace")
        if photos:                                              # flechas = alerón y elevador, gas fijo
            go("Trainer", 14)
            q = open(cfg).read()
            for a, b in ((0, 6), (1, 7), (3, 8)):
                q = re.sub(rf'mControlPerChannel_{a}="\d+"', f'mControlPerChannel_{a}="{b}"', q)
            for a in range(3):
                q = re.sub(rf'(<ControllerControlSettings_8_{a} [^>]*?mTrim=")[^"]*', rf"\g<1>{gas}", q)
            c = os.path.join(T, "s.c")
            open(c, "w").write(SHIM)
            subprocess.run(["gcc", "-shared", "-fPIC", "-O2", "-w", "-o", os.path.join(T, "s.so"), c, "-ldl"], check=True)
            off = next(x.split()[0] for x in subprocess.run(["nm", exe], capture_output=True, text=True).stdout.splitlines() if x.endswith(" SDL_SendKeyboardKey"))
            env.update(LD_PRELOAD=os.path.join(T, "s.so"), KEYS=keys, KEY_OFF=off, SHOT_MS="700")
        for n, raw in designs(sel):
            for kind in kinds:
                pk = ps.export(raw, kind, name=f"{n}_{kind[:4]}")
                r = ps.install(pk, base, replace=True)
                shutil.copy(r["settings"], os.path.join(run, "SystemSettings", "Aeroplane", pk.folder + ".xml"))
                if photos:
                    open(cfg, "w").write(q)
                    env["SHOT_DIR"] = os.path.join(photos, pk.folder)
                    os.makedirs(env["SHOT_DIR"], exist_ok=True)
                rc, log = go(pk.folder, secs)
                yield n, kind, pk, rc, log


def program_log(n, kind, pk, rc, log):
    """Lo que dice el registro: sin errores al cargar, y el mismo CG que el taller."""
    pl, t = Plane(pk.files), f"{n} {kind}"
    chk(rc == 0, f"{t}: PicaSim terminó con {rc}")
    chk("Starting main loop" in log and "main() exiting normally" in log, f"{t}: no llegó a volar")
    m = re.search(r"CG x position is\s+(\S+)\s+(\S+)\s+(\S+)", log)
    if chk(m, f"{t}: el registro no trae el CG"):
        g = np.array([float(x) for x in m.groups()])
        chk(np.abs(g - pl.cg).max() < .0011 and abs(-g[0] * 1000 - pk.report["cg_x"]) < 1.1, f"{t}: CG en PicaSim {g}, calculado {pl.cg.round(3)}")
    chk(f"Loading UserData/Aeroplanes/{pk.folder}/modelo.ac" in log, f"{t}: no cargó el modelo")
    ig = r"font.png|settings.xml|AC3D Object: name = (?!Mando|Helice|Avion)"      # avisos de la primera vez que se abre y de los modelos del paisaje
    err = [x for x in log.splitlines() if re.search(r"(?i)error|fail|missing|assert|unhandled|expected|ignoring|can't|no maxRPM|default (box|section)", x) and not re.search(ig, x)]
    chk(not err, f"{t}: {err[:4]}")
    return m.groups() if m else None


def main():
    A = sys.argv[1:]
    kinds, csv = ["print3d", "foamboard"], None
    if "--kind" in A:
        i = A.index("--kind")
        kinds = [A[i + 1]]
        del A[i:i + 2]
    if "--csv" in A:
        i = A.index("--csv")
        csv = A[i + 1]
        del A[i:i + 2]
    what, rest = (A[0] if A else "fisica"), A[1:]
    if what in ("fisica", "vuelo"):
        rows = []
        for n, raw in designs(rest):
            for k in kinds:
                try:
                    r = physics_checks(n, raw, k) if what == "fisica" else fly(n, raw, k)
                    if r:
                        rows.append(r)
                except Exception as e:
                    import traceback
                    traceback.print_exc()
                    chk(False, f"{n} {k}: {type(e).__name__}: {e}")
        table(rows, csv)
    elif what == "doc":
        doc_check(rest[0], rest[1:], kinds)
    elif what == "instalar":
        install_check()
    elif what == "api":
        api_check(int(rest[0]))
    elif what == "pagina":
        page_check(rest[0], rest[1])
    elif what == "programa":
        ph = None
        if "--fotos" in rest:
            i = rest.index("--fotos")
            ph = os.path.abspath(rest[i + 1])
            del rest[i:i + 2]
        kw = {}
        for k in ("teclas", "escenario", "segundos", "gas"):
            if "--" + k in rest:
                i = rest.index("--" + k)
                kw[{"teclas": "keys", "escenario": "scenery", "segundos": "secs", "gas": "gas"}[k]] = rest[i + 1] if k in ("teclas", "escenario") else float(rest[i + 1])
                del rest[i:i + 2]
        for n, kind, pk, rc, log in program_check(rest[0], rest[1:], kinds, ph, **kw):
            print(n, kind, "CG en PicaSim:", program_log(n, kind, pk, rc, log), "taller:", pk.report["cg_x"], flush=True)
    else:
        print(__doc__)
        return 2
    print(f"{ok} bien, {bad} mal")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
