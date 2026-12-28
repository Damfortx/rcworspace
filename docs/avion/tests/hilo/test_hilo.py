"""«Para hilo caliente»: las piezas de hilo_geo.js (navegador) contra la geometría del SERVIDOR (mech3d/aircraft*.py), que no comparte código con ella.
    .venv/bin/python docs/avion/tests/hilo/test_hilo.py [PARTE/DE] [--casos] [--solo tipo,tipo]       (38 tipos × 3 envergaduras + los casos raros de abajo; con 6 partes, menos de un minuto cada una)
Por diseño: cada STL cerrado, orientado, de volumen positivo, con dos caras planas en Z = 0 y Z = largo, todo ≥ 0; M es un giro (nunca un espejo);
y, volviendo a poner cada pieza en su sitio, la superficie del avión tomada en puntos al azar: cubierta entera, a no más del error que dice la guía, y dentro de los tacos de lijar."""
import json, math, os, struct, subprocess, sys, tempfile
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, "..", "..", "..", "..")); sys.path.insert(0, ROOT); sys.dont_write_bytecode = True
from mech3d import aircraft as A, aircraft_body as B, aircraft_pod as PO, aircraft_fw as FW  # noqa: E402
ARG = sys.argv[1:]; SOLO = ARG[ARG.index("--solo") + 1].split(",") if "--solo" in ARG else None; PART = next((a for a in ARG if "/" in a and a[0].isdigit()), "1/1"); K, N = map(int, PART.split("/"))
RNG = np.random.default_rng(7); MAL = []; n_ok = 0; EXTRA = 0.12      # mm: lo que puede sumar el muestreo y la diferencia navegador-servidor
D = lambda t, q="def": json.load(open(os.path.join(HERE, "..", "designs", t + ".json"), encoding="utf-8"))["designs"][q]


def chk(ok, what):
    global n_ok
    n_ok += bool(ok)
    if not ok: MAL.append(what); print("  MAL", what, flush=True)
    return ok


def casos():
    """Lo que la galería no trae junto: torsión fuerte, otro perfil en la punta, quiebros, elíptica con diedro, V con incidencia, flecha, dos derivas inclinadas, derivas de punta inclinadas, tramos largos"""
    def m(t, **k):
        d = json.loads(json.dumps(D(t)))
        for a, v in k.items():
            o, *r = a.split("__"); x = d
            while r: x = x.setdefault(o, {}) if not isinstance(x.get(o), dict) else x[o]; o, *r = r
            x[o] = v
        d["name"] = "Caso"; return d
    return {
        "c_torsion": m("trainer", wing__twist=-6, wing__tip_airfoil="naca:0010", wing__sweep=90, wing__dihedral=7), "c_eliptica": m("warbird", wing__dihedral=8, wing__twist=-4, wing__tip_airfoil="naca:2409"),
        "c_quiebros": m("sailplane_t", wing__shape="panels", wing__panels=[{"y": 200, "chord": 190, "x": 5, "dihedral": -12}, {"y": 450, "chord": 160, "x": 20, "dihedral": 18}, {"y": 700, "chord": 120, "x": 45, "dihedral": 40}], wing__incidence=3),
        "c_v": m("sailplane_v", htail__incidence=-3, htail__dihedral=4, tail__vangle=45), "c_v_inv": m("survey", htail__incidence=2), "c_derivas": m("jet_twin_tail", tail__cant=25, tail__ventral=0.2), "c_punta_poco": m("fw_zagi", winglets__cant=6),
        "c_punta_fuera": m("fw_zagi", winglets__cant=20, wing__dihedral=3), "c_flecha": m("fw_glider", wing__sweep=420, wing__kink={"on": True, "y": 150, "chord": 260, "sweep": 90}, wing__twist=-7, wing__twist_auto=False), "c_largo": m("glider", wing__span=3200, wing__dihedral=3),
        "c_mini": m("trainer", wing__span=400, wing__root_chord=80, wing__tip_chord=40, htail__span=120, vtail__height=50), "c_macizo_tabla": m("profile3d", fuselage__length=1300), "c_clasico_raro": m("trainer", fuselage__round=0.1, fuselage__nose=20, fuselage__tail_w=10, fuselage__tail_h=10),
        "c_delta": m("delta_edf", wing__dihedral=-3, wing__incidence=1.5), "c_canard_real": m("canard", wing2__incidence=2, wing2__dihedral=5), "c_fw_capsula": m("fw_zagi", pod__shape="canopy", pod__length=260),
    }


def carga(f):
    b = open(f, "rb").read(); n = struct.unpack("<I", b[80:84])[0]; assert len(b) == 84 + 50 * n
    r = np.frombuffer(b[84:], dtype=np.dtype([("n", "<3f4"), ("v", "<9f4"), ("a", "<u2")])); return r["v"].reshape(-1, 3, 3).astype(float), r["n"].astype(float)


def malla(q, p, T, nn):
    V, inv = np.unique(T.reshape(-1, 3), axis=0, return_inverse=True); F = inv.reshape(-1, 3)      # (vértices iguales bit a bit: lo que ve un programa al abrirlo)
    e = np.vstack([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]).astype(np.int64); k = e[:, 0] * len(V) + e[:, 1]; r = e[:, 1] * len(V) + e[:, 0]
    c = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]); a = np.linalg.norm(c, axis=1); vol = np.einsum("ij,ij->i", T[:, 0], np.cross(T[:, 1], T[:, 2])).sum() / 6
    chk(len(np.unique(k)) == len(k) and set(k) == set(r), f"{q} {p['id']}: malla abierta, pellizcada o mal orientada"); chk(vol > 0 and abs(vol - p["vol"]) < 1 + 1e-4 * vol, f"{q} {p['id']}: volumen {vol} ≠ {p['vol']}")
    chk((a > 0).all() and (np.einsum("ij,ij->i", c / np.maximum(a, 1e-12)[:, None], nn)[a > 1e-3] > 0.99).all(), f"{q} {p['id']}: triángulos sin área o normales mal")
    z = np.unique(V[:, 2]); chk(len(z) == 2 and z[0] == 0 and abs(z[1] - p["L"]) < 1e-3 and V.min() >= 0 and (V.min(0) == 0).all(), f"{q} {p['id']}: caras o coordenadas {z} {V.min(0)}")
    M = np.array(p["M"][:3]); chk(np.allclose(M @ M.T, np.eye(3), atol=1e-6) and np.linalg.det(M) > 0.999, f"{q} {p['id']}: la colocación no es un giro (det {np.linalg.det(M):.3f})")


def corte(T, z):
    """La sección de la malla a la altura z, como segmentos (los triángulos de las tapas no cuentan)"""
    lo, hi = T[:, :, 2].min(1), T[:, :, 2].max(1); T = T[hi - lo > 1e-6]; S = []
    for t in T:
        P = []
        for i in range(3):
            a, b = t[i], t[(i + 1) % 3]
            if (a[2] - z) * (b[2] - z) < 0: P.append(a[:2] + (b[:2] - a[:2]) * (z - a[2]) / (b[2] - a[2]))
        if len(P) == 2: S.append(P)
    return np.array(S)


def a_seg(P, S):
    a, d = S[:, 0], S[:, 1] - S[:, 0]; l = np.maximum((d * d).sum(1), 1e-18); w = P[:, None] - a[None]; t = np.clip((w * d[None]).sum(2) / l, 0, 1); return np.sqrt((((w - t[..., None] * d[None]) ** 2).sum(2)).min(1))


def dentro(P, S):
    x, y = P[:, 0][:, None], P[:, 1][:, None]; a, b = S[:, 0], S[:, 1]; c = (a[:, 1] > y) != (b[:, 1] > y)
    with np.errstate(divide="ignore", invalid="ignore"): u = a[:, 0] + (y - a[:, 1]) * (b[:, 0] - a[:, 0]) / (b[:, 1] - a[:, 1])
    return ((c & (x < u)).sum(1) % 2) == 1


def compara(q, nombre, P, piezas, mallas, borde=0.05):
    """P: puntos de la superficie de verdad, por estaciones. Cada uno tiene que estar en la piel de una de estas piezas (≤ su error) o dentro de su taco"""
    falta = np.full(len(P), 1e9); tac = np.zeros(len(P), bool); quien = np.zeros(len(P), int); peor = {}
    for i, p in enumerate(piezas):
        M = np.array(p["M"]); l = (P - M[3]) @ M[:3].T; T = mallas[p["id"]]; ok = np.where((l[:, 2] > -borde) & (l[:, 2] < p["L"] + borde))[0]
        for z in np.unique(np.round(l[ok, 2], 1)):
            j = ok[np.round(l[ok, 2], 1) == z]; S = corte(T, min(max(z, 1e-4), p["L"] - 1e-4))
            if not len(S): continue
            e = a_seg(l[j, :2], S)
            for h in p.get("hoyos", []):      # la boca de la ranura de un tubo no es piel: ahí falta espuma a propósito
                u = z / p["L"]; c = [h["a"][k] + (h["b"][k] - h["a"][k]) * u for k in (0, 1)]; e = np.where((np.abs(l[j, 0] - c[0]) < h["w"] / 2 + 0.3) & (l[j, 1] < c[1]), np.minimum(e, 0.0), e)
            if p["lija"]: e = np.where(dentro(l[j, :2], S), 0, e)
            if p.get("tabla"): e = np.where(dentro(l[j, :2], S), np.minimum(e, np.minimum(np.abs(l[j, 2]), np.abs(p["L"] - l[j, 2]))), e)      # (las dos caras de la plancha)
            b = e < falta[j]; falta[j[b]] = e[b]; quien[j[b]] = i; tac[j[b]] = bool(p["lija"])
    for i, p in enumerate(piezas):
        e = falta[(quien == i) & (falta < 1e8)]; e = float(e.max()) if len(e) else 0.0; peor[p["id"]] = e; lim = 0.2 + EXTRA if p["lija"] else p["err"] + EXTRA; chk(e <= lim, f"{q} {p['id']}: se aparta {e:.2f} mm y dice {p['err']:.2f}{' (taco)' if p['lija'] else ''}")
    sin = int((falta > 1e8).sum()); chk(sin == 0, f"{q} {nombre}: {sin} de {len(P)} puntos sin pieza"); return peor


def hueco(P, T):
    """¿están estos puntos FUERA del sólido T? (rayo oblicuo, paridad)"""
    u = np.array([0.0123, 0.0371, 1.0]); a, b, c = T[:, 0], T[:, 1], T[:, 2]; e1, e2 = b - a, c - a; h = np.cross(u, e2); k = np.einsum("ij,ij->i", e1, h); ok = np.abs(k) > 1e-12; a, e1, e2, h, k = a[ok], e1[ok], e2[ok], h[ok], k[ok]; n = np.zeros(len(P), int)
    for i, p in enumerate(P):
        s = p - a; v = np.einsum("ij,ij->i", s, h) / k; q = np.cross(s, e1); w = (q @ u) / k; t = np.einsum("ij,ij->i", e2, q) / k; n[i] = ((v >= 0) & (w >= 0) & (v + w <= 1) & (t > 0)).sum()
    return n % 2 == 0


def tubos(q, d, S, r, PZ, ML, dirr):
    """Cada larguero del SERVIDOR tiene su agujero: por el eje y casi hasta el radio no hay espuma, y un poco más afuera sí"""
    ENT = {e["id"]: carga(os.path.join(dirr, f"{q}.entera.{e['id']}.stl"))[0] for e in r["enteras"]}; falta = {(h["zona"], h["d"]) for h in r["huecos"] if h["falta"]}
    for k, s in S.items():
        fw = d.get("type") == "flying_wing"; fn = A._hook("wing_tools") if not fw else None
        try: s.passes = [it[0].axis_m3d for it in (fn(d, k, s) or []) if getattr(it[0] if isinstance(it, (tuple, list)) else it, "m3d_pass", False)] if fn else []      # (el escape de la turbina corre el principio del tubo)
        except Exception as e: chk(False, f"{q} {k}: {e}")
        for sp in (d[k].get("spars") or []):
            if sp.get("kind", "tube") not in ("tube", "rod"): continue
            for sa, sb, a, b in ([(0, 0, s.point(0, sp["pos"]), s.point(sp.get("end", 1.0), sp["pos"]))] if fw else A._spar_runs(s, sp, 0.2, [], k)):
                a, b = np.asarray(a, float), np.asarray(b, float); L = np.linalg.norm(b - a); t = (b - a) / L; x = np.array([1.0, 0, 0]); x -= t * (x @ t); x /= np.linalg.norm(x); y = np.cross(t, x); fin = max((v["y"][1] for v in r["tubos"] if v["zona"] == k and abs(v["d"] - sp["d"]) < 0.01), default=0); L *= min(1, max(0.3, (fin - sa) / (sb - sa))) if sb > sa else 1; pos = np.r_[4, RNG.uniform(4, L - 4, 5), L - 4]; R = sp["d"] / 2
                w = lambda rr, an: np.asarray(s.to_world(np.array([a + t * u + rr * (math.cos(g) * x + math.sin(g) * y) for u in pos for g in an])), float); an = np.arange(8) * math.pi / 4 + 0.05
                den = np.vstack([w(0, [0]), w(R - (0.45 if fw else 0.12), an)]); lej = np.r_[pos, np.repeat(pos, 8)]; mano = max((h["mano"] for h in r["huecos"] if h["zona"] == k and abs(h["d"] - sp["d"]) < 0.01), default=0); fue = w(R + 0.45, [0.05, math.pi - 0.05])
                for lado in ("R", "L") if s.sides == 2 else ("",):
                    m = [1, -1, 1] if lado == "L" else [1, 1, 1]
                    chk(hueco(den * m, ENT[k + lado]).all(), f"{q} {k}{lado}: el larguero Ø{sp['d']} no tiene su agujero en la parte entera (a {sorted(set(np.round(lej[~hueco(den * m, ENT[k + lado])])))} de {L:.0f})"); chk(not hueco(fue * m, ENT[k + lado]).any(), f"{q} {k}{lado}: agujero de Ø{sp['d']} demasiado grande en la parte entera")
                    if (k, sp["d"]) in falta: continue
                    F = [p for p in PZ if p["zona"] == k and p["lado"] == lado]; vis = np.zeros(len(den), bool); esp = np.zeros(len(den), bool)
                    for p in F:
                        M = np.array(p["M"]); l = (den * m - M[3]) @ M[:3].T; j = (l[:, 2] > 0.02) & (l[:, 2] < p["L"] - 0.02); vis |= j
                        if j.any(): esp[np.where(j)[0]] |= ~hueco(l[j], ML[p["id"]]) & (lej[j] < L - mano * 1.1 - max(6, 2 * sp["d"])) & ((sa < 1) | (lej[j] > 2 * sp["d"]))      # (justo en un quiebro mandan los dos biseles)
                    chk(vis.any() and not esp.any(), f"{q} {k}{lado}: espuma donde va el larguero Ø{sp['d']} en los tramos ({esp.sum()} de {len(esp)})")


def prueba(q, raw, r, dirr):
    if not chk("error" not in r, f"{q}: {r.get('error', '')[:300]}"): return
    d = A.normalize_design(raw); PZ, ML = r["piezas"], {}
    for p in PZ: T, nn = carga(os.path.join(dirr, f"{q}.{p['id']}.stl")); malla(q, p, T, nn); ML[p["id"]] = T
    de = lambda z, s=None: [p for p in PZ if p["zona"] == z and (s is None or p["lado"] == s)]; out = {}
    # alas, colas y derivas: estaciones al azar de Surf, puestas en el mundo con SU matriz
    S = {k: v for k, v in A.surfaces(d).items()}; mías = {p["zona"] for p in PZ} & {"wing", "wing2", "wing3", "htail", "vtail"}; chk(set(S) == mías, f"{q}: superficies {set(S)} ≠ {mías}")
    for k, s in S.items():
        ts = np.unique(np.r_[0.0005, RNG.uniform(0.0005, 1, 34), [min(max(y / s.L, 0.001), 0.999) for y in (getattr(s, "_y", []))]]); P = []
        for t in ts:
            o = s.outline(t); o = np.asarray(o, float); g = np.vstack([o, (o + np.roll(o, -1, 0)) / 2]); w = np.asarray(s.to_world(s.place(t, g)), float); P.append(w)
        P = np.vstack(P)
        if s.roll and not s.vert: P = P[P[:, 1] >= 0]      # cola en V: cada mitad acaba en el plano del centro
        for lado in ("R", "L") if s.sides == 2 else ("",):
            Q = P * [1, -1, 1] if lado == "L" else P; F = de(k, lado); ult = F[-1]; M = np.array(ult["M"]); z = (Q - M[3]) @ M[2]
            pico = (z > ult["L"]) & (z < ult["L"] + 1.3 * 1.01); Q = Q[~pico]      # la cara de la punta va a escuadra: ese pico (≤ 1,2 mm) está en el error dicho
            chk(not pico.any() or ult["err"] + 0.02 >= (z[pico] - ult["L"]).max() or bool(ult["lija"]), f"{q} {k}{lado}: el pico de la punta ({(z[pico] - ult['L']).max() if pico.any() else 0:.2f}) no está en su error")
            out.update(compara(q, k + lado, Q, F, ML))
        a, b = de(k, "R"), de(k, "L")
        if b: chk(len(a) == len(b) and all(x["caja"] == y["caja"] and x["inv"] != y["inv"] for x, y in zip(a, b)), f"{q} {k}: derecha e izquierda no son pareja")
    tubos(q, d, S, r, PZ, ML, dirr)
    # fuselaje, flotadores y cápsula
    F = B.make_fus(d) if d.get("fuselage", {}).get("on") and d.get("type") != "flying_wing" else None; chk(bool(F) == bool(de("fuselage")), f"{q}: fuselaje")
    ang = np.linspace(0, 2 * math.pi, 180, endpoint=False) + 0.003
    def cuerpo(F, z, lado, off):
        P = np.vstack([[F.ring_point(X, 0.0, a) for a in ang] for X in np.r_[0.002, RNG.uniform(0, F.Ln, 60), F.Ln - 0.002]]) + off; out.update(compara(q, z + lado, P, de(z, lado), ML))
    if F:
        ty = getattr(F, "ty", 0) or 0
        for lado, y in ((("R", ty), ("L", -ty)) if ty else (("", 0),)): cuerpo(F, "fuselage", lado, [0, y, 0])
    fl = de("float", "R")
    if fl:
        f = (B.gear_layout(d, F, S) or {}).get("float")
        if chk(bool(f), f"{q}: el servidor no pone flotadores"):
            b = B.float_body(f["L"], f["w"], f["h"])
            for lado, s in (("R", 1), ("L", -1)): cuerpo(b, "float", lado, [f["x"], s * f["y"], f["zm"]])
    if de("pod"):
        p = d["pod"]; zb = FW.pod_zb(d); sec = (lambda X: PO.section(p, X, zb, 121)) if p.get("shape") else (lambda X: FW.pod_sec(p, X, zb, K=121))
        P = np.vstack([sec(X) for X in p["x"] + p["length"] * np.r_[0.0005, RNG.uniform(0, 1, 40), 0.9995]]); out.update(compara(q, "pod", P, de("pod"), ML))
    if de("winglet"):
        vv, tt = FW.winglet_shape(d, S["wing"], A.get_airfoil(d["winglets"]["airfoil"])).tessellate(0.05); V = np.array([[v.X, v.Y, v.Z] for v in vv]); T = np.array([[V[i] for i in t] for t in tt]); u = RNG.dirichlet([1, 1, 1], len(T)); E = np.einsum("ijk,ij->ik", T, u); n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]); n /= np.maximum(np.linalg.norm(n, axis=1), 1e-9)[:, None]
        for lado, sg in (("R", 1), ("L", -1)):
            L = de("winglet", lado); tapa = np.zeros(len(E), bool)
            for p in L: tapa |= (np.abs(n * [1, sg, 1] @ np.array(p["M"][2])) > 0.95)      # (las dos caras de los extremos)
            out.update(compara(q, "winglet" + lado, (E * [1, sg, 1])[~tapa], L, ML))
    return out


def main():
    tipos = sorted(f[:-5] for f in os.listdir(os.path.join(HERE, "..", "designs")) if f.endswith(".json")); C = casos(); Q = {f"{t}.{e}": D(t, e) for t in tipos for e in ("def", "min", "max")}; Q.update({f"{k}.x": v for k, v in C.items()})
    if SOLO: Q = {k: v for k, v in Q.items() if k.split(".")[0] in SOLO}
    if "--casos" in ARG: Q = {k: v for k, v in Q.items() if k.startswith("c_")}
    Q = dict(list(Q.items())[K - 1::N])
    with tempfile.TemporaryDirectory(prefix="hilo_", dir=os.environ.get("TMPDIR")) as tmp:
        for k, v in Q.items():
            if k.startswith("c_"): json.dump(v, open(os.path.join(tmp, k.split(".")[0] + ".json"), "w"))
        subprocess.run(["node", os.path.join(HERE, "dump.mjs"), tmp, *Q], check=True); tot, peor, ms = 0, (0, ""), 0
        for k, v in Q.items():
            r = json.load(open(os.path.join(tmp, k + ".json"))); o = prueba(k, v, r, tmp) or {}; P = r.get("piezas", []); tot += len(P); ms = max(ms, r.get("ms", 0)); e = max(((x, i) for i, x in o.items()), default=(0, "")); peor = max(peor, (e[0], f"{k} {e[1]}"))
            print(f"{k:22} {len(P):3} piezas ({sum(bool(p['lija']) for p in P)} tacos) · medido {e[0]:.2f} · dicho {max((p['err'] for p in P), default=0):.2f} · {r.get('ms', 0):.0f} ms · agujeros {sum(h['va'] and not h['falta'] for h in r.get('huecos', []))}/{len(r.get('huecos', []))}{' FALTA ' + ','.join(h['zona'] + str(h['d']) for h in r['huecos'] if h['falta'] or not h['va']) if any(h['falta'] or not h['va'] for h in r.get('huecos', [])) else ''} a mano {max([h['mano'] for h in r.get('huecos', [])] or [0])}", flush=True)
    print(f"\n{len(Q)} diseños, {tot} piezas, {n_ok} comprobaciones bien, {len(MAL)} mal · mayor error medido {peor[0]:.2f} mm ({peor[1]}) · la más lenta, {ms:.0f} ms"); sys.exit(1 if MAL else 0)


if __name__ == "__main__": main()
