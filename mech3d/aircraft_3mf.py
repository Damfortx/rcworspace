"""Con qué ajustes se imprime cada pieza: paredes, capas, relleno, borde, soportes, costura y velocidad.

Aquí se DECIDE (con lo que el taller sabe de cada pieza y con su malla ya colocada); el proyecto .3mf lo ESCRIBE app/static/plane/print3mf.js en el
navegador, a partir de los STL del ZIP. Así cambiar de laminador, la altura de capa o el borde es instantáneo y no hay que volver a calcular ni guardar
nada, y lo ya hecho de la galería (deploy/ready) no crece: sólo lleva este plan.

`plan(d, recs, files)` → dict que va en el ZIP como FILE:
  v, mat, cama, primero (números de las piezas de la placa de prueba), piezas: [{n, g, k, w, t, b, r, z, h, x, …}], leeme: {programa: [renglones]}
  por pieza: n número (el del archivo) · g grupo · k clase · w perímetros · t/b milímetros cerrados arriba/abajo · r relleno % · z velocidad de las paredes (0: la
  de la persona) · h borde en mm · s soportes · m material propio · f no cabe en la cama · x gramos que promete el taller
"""
import math

import numpy as np

FILE = "impresion.json"
VERSION = 1
STL = np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])
START, END = "EMPIEZA AQUÍ", "— — —"                            # el trozo del LÉEME que cambia con el programa
# LW-PLA: por dónde empezar. El flujo sale de la densidad con la que el taller pesa las piezas (0,8 g/cm³) frente a la del plástico sin espumar (1,24)
LW = {"temp": 220, "flow": 0.65}
SPEED = 60                                                      # mm/s de las paredes finas: con más, un ala de 20 cm de alto tiembla; en LW-PLA, además, espuma parejo
# lo que lleva carga (motor, tren, alas): una pared más
CLOSED = ("wing", "wing2", "wing3", "winglet", "htail", "vtail")      # huecas y cerradas: por dentro no entra un soporte ni se podría quitar
STRONG = ("gear_block", "motor_mount", "tail_mount", "boom_mount", "tail_skid", "skid_", "float_leg", "tipstrut", "strut", "cabane")


def measure(stl):
    """De la malla ya colocada, en mm² y mm: (lo que toca la cama, lo que queda en voladizo visto desde ella, de eso lo que es techo plano, la sombra, el alto)."""
    v = np.frombuffer(stl, STL, -1, 84)["v"].astype(float)
    if not len(v):
        return 0.0, 0.0, 0.0, 1.0, 0.0
    c = np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0])
    A = np.linalg.norm(c, axis=1)
    nz = c[:, 2] / np.maximum(A, 1e-12)
    flat = np.abs(c[:, 2]) / 2                                  # cada triángulo visto desde arriba
    lo, hi = v.min((0, 1)), v.max((0, 1))
    touch = float(flat[(nz < -0.5) & (v[:, :, 2].max(1) < lo[2] + 0.3)].sum())
    # lo primero que se ve mirando desde la cama, en cuadros de 1 mm: con mucha pendiente y en el aire, es voladizo
    k = np.where(nz < -1e-3)[0]
    m = np.minimum(np.ceil(flat[k] * 4).astype(int) + 1, 40000)
    ix = np.repeat(k, m)
    r = np.random.default_rng(1).random((len(ix), 2))
    s = np.sqrt(r[:, 0])
    P = (1 - s)[:, None] * v[ix, 0] + (s * (1 - r[:, 1]))[:, None] * v[ix, 1] + (s * r[:, 1])[:, None] * v[ix, 2]
    cell = (P[:, 1] - lo[1]).astype(int) * (int(hi[0] - lo[0]) + 1) + (P[:, 0] - lo[0]).astype(int)
    o = np.lexsort((P[:, 2], cell))
    first = o[np.unique(cell[o], return_index=True)[1]]
    air = P[first, 2] > lo[2] + 1.0
    down = nz[ix[first]]
    return touch, float(((down < -math.cos(math.radians(40))) & air).sum()), float(((down < -0.97) & air).sum()), float(max(len(first), 1)), float(hi[2] - lo[2])


def born(stl, least=0.6):
    """Trozos que nacen en el aire, sin nada debajo en su propia capa: [(z, mm que suben sueltos hasta unirse al resto, x, y, mm² de su corte)].
    Se barre la malla de abajo arriba uniendo vértices vecinos: cada mínimo que no está en la cama empieza un trozo suelto; se acaba donde toca a otro nacido antes."""
    return born_v(np.frombuffer(stl, STL, -1, 84)["v"].astype(float), least)


def born_v(v, least=0.6):
    """Lo mismo, con los triángulos ya sueltos: v[n, 3 vértices, xyz], con Z hacia arriba en la cama."""
    if not len(v):
        return []
    P, T = np.unique(np.round(v.reshape(-1, 3), 3), axis=0, return_inverse=True)
    T, z = T.reshape(-1, 3), P[:, 2]
    E = np.vstack([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])
    low = np.full(len(P), np.inf)
    np.minimum.at(low, E[:, 0], z[E[:, 1]])
    np.minimum.at(low, E[:, 1], z[E[:, 0]])
    if not ((low >= z - 1e-4) & (z > z.min() + 1.0)).any():      # lo normal: sin mínimos en el aire, no hay nada que barrer
        return []
    o = np.argsort(z, kind="stable")
    rank = np.empty(len(P), int)
    rank[o] = np.arange(len(P))
    a, b = rank[E[:, 0]], rank[E[:, 1]]
    hi, lo = np.maximum(a, b), np.minimum(a, b)
    k = np.argsort(hi, kind="stable")
    up, zz, found = list(range(len(P))), z[o].tolist(), []

    def top(i):
        while up[i] != i:
            up[i] = up[up[i]]
            i = up[i]
        return i
    for h, q in zip(hi[k].tolist(), lo[k].tolist()):
        i, j = sorted((top(h), top(q)))
        if i != j:                                              # j nació más arriba: aquí deja de estar suelto
            if zz[h] - zz[j] > least and zz[j] > zz[0] + 1.0:
                found.append((int(o[j]), zz[h] - zz[j]))
            up[j] = i
    out = []
    for i, d in found:                                          # ¿es material o el fondo de un hueco? El corte un poco más arriba lo dice: su área, con signo
        cut = z[i] + min(d * 0.9, 1.0) + 1e-5
        m, under = np.zeros(len(P), bool), z < cut
        m[i] = True
        n = 0
        while n != m.sum():
            n = m.sum()
            t = T[m[T].any(1)].ravel()
            m[t[under[t]]] = True
        t = T[m[T].any(1)]
        t = t[(z[t] >= cut).any(1)]
        q, area = P[t] - [P[i, 0], P[i, 1], cut], 0.0
        for a, b, c in q:
            s = [u + (w - u) * (-u[2] / (w[2] - u[2])) for u, w in ((a, b), (b, c), (c, a)) if (u[2] < 0) != (w[2] < 0)]
            if len(s) == 2:
                nor = np.cross(b - a, c - a)
                e = abs(s[0][0] * s[1][1] - s[0][1] * s[1][0]) / 2
                area += e if float(nor[0] * s[0][0] + nor[1] * s[0][1]) > 0 else -e
        if area > 0:
            out.append((round(float(z[i]), 1), round(d, 1), round(float(P[i, 0])), round(float(P[i, 1])), round(area, 1)))
    return out


def _loops(v, h):
    """Contornos del corte a la altura h de una malla de triángulos sueltos v[n, 3, xyz]: [(tramos [m, 2, xy], área con signo, largo)]. Con el material a la izquierda: área > 0 = por fuera."""
    d = v[:, :, 2] - h
    k = (d.min(1) < 0) & (d.max(1) >= 0)
    t, d = v[k], d[k]
    if not len(t):
        return []
    s = d < 0
    i, r = np.where(s.sum(1) == 1, s.argmax(1), (~s).argmax(1)), np.arange(len(t))
    A, B = (t[r, i, :2] + (d[r, i] / (d[r, i] - d[r, j]))[:, None] * (t[r, j, :2] - t[r, i, :2]) for j in ((i + 1) % 3, (i + 2) % 3))
    n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    w = (B[:, 1] - A[:, 1]) * n[:, 0] - (B[:, 0] - A[:, 0]) * n[:, 1] < 0
    S = np.stack([np.where(w[:, None], B, A), np.where(w[:, None], A, B)], 1)
    _, e = np.unique(np.round(S.reshape(-1, 2), 2), axis=0, return_inverse=True)
    up = list(range(int(e.max()) + 1))

    def top(q):
        while up[q] != q:
            up[q] = up[up[q]]
            q = up[q]
        return q
    for a, b in e.reshape(-1, 2).tolist():
        up[top(a)] = top(b)
    g, out = np.array([top(a) for a in e.reshape(-1, 2)[:, 0].tolist()]), []
    for q in np.unique(g):
        L = S[g == q]
        c = L[0, 0]
        x, y = L[:, 0] - c, L[:, 1] - c
        out.append((L, float((x[:, 0] * y[:, 1] - x[:, 1] * y[:, 0]).sum()) / 2, float(np.linalg.norm(L[:, 1] - L[:, 0], axis=1).sum())))
    return out


SKIP = 0.27                                                     # grueso medio (mm) por debajo del cual el laminador se salta una pared que acaba en filo (su centro no llega a 0,38)


def filo(v, step=1.0):
    """Lo que `born` no ve: piel pegada a la cama sólo por un filo tan fino que el laminador se lo salta, así que en realidad nace en el aire (en `glider`, 104 mm de techo detrás
    del ala). Se corta cada `step` mm y se sigue hacia arriba lo que de verdad se imprime: [(z, mm que sube suelto, x, y, mm² de su corte)], como born_v."""
    if not len(v):
        return []
    z0, z1, prev, out = float(v[:, :, 2].min()), float(v[:, :, 2].max()), None, []
    last = []                                                   # (y los tres cortes de antes: un filo tan corto no despega nada, y donde una tirita se junta con la piel sale uno)

    def near(A, B):                                             # ¿se pisan casi? (de los puntos de uno a los tramos del otro, y al revés)
        if (A[0] > B[1] + 0.5).any() or (B[0] > A[1] + 0.5).any():
            return False
        for p, q in ((A[2], B[2]), (B[2], A[2])):
            u = q[:, 1] - q[:, 0]
            w = p[:, 0][:, None] - q[:, 0][None]
            t = np.clip((w * u).sum(2) / np.maximum((u * u).sum(1), 1e-12), 0, 1)
            if (np.linalg.norm(w - t[..., None] * u, axis=2) < 1.6).any():
                return True
        return False
    old = []
    for h in np.arange(z0 + 0.15, z1 - 0.1, step):
        now = []
        for L, a, p in _loops(v, float(h)):
            if a <= 0 or 2 * a / max(p, 1e-6) < SKIP:           # (los huecos no cuentan)
                continue
            q = L.reshape(-1, 2)
            me = [q.min(0), q.max(0), L, None, a]               # None = apoyado; si no, dónde nació: (z, x, y)
            if prev is not None:
                under = [o for o in prev if near(me, o)] or [o for o in last if near(me, o)]      # (`last`: del más nuevo al más viejo)
                if not under:
                    me[3] = [float(h), float(q[:, 0].mean()), float(q[:, 1].mean()), a]
                elif all(o[3] is not None for o in under):
                    me[3] = min((o[3] for o in under), key=lambda o: o[0])
                else:
                    for o in under:                             # aquí se une a lo firme
                        if o[3] is not None and o[3] not in [k[0] for k in out]:
                            out.append((o[3], float(h) - o[3][0]))
            now.append(me)
        old = [prev or []] + old[:2]
        last, prev = [o for q in old for o in q], now or prev
    return [(round(b[0], 1), round(up, 1), round(b[1]), round(b[2]), round(b[3], 1)) for b, up in out if up > 1.2]


def settings(p, material, m, air=()):
    """Ajustes de una pieza. p: registro de aircraft_build; m: measure(stl); air: born(stl)."""
    touch, hang, roof, shade, tall = m
    info, pid, g = p["head"]["info"], p["id"], p["group"]
    own = "petg" if info.get("material") == "PETG" and material != "petg" else None
    if pid.startswith("horn_"):
        q = dict(k="maciza", w=3, t=0.8, b=0.8, r=100)
    elif pid == "gear_leg":
        q = dict(k="fuerte", w=6, t=1.2, b=1.2, r=40)
    elif pid.endswith("_key") or pid.startswith(STRONG) or pid.startswith("servo_tray"):
        q = dict(k="fuerte", w=3, t=0.8, b=0.8, r=15)
    elif g == "wheel":
        q = dict(k="rueda", w=2, t=0.8, b=0.8, r=15)
    elif info.get("wall"):                                      # la pared ya viene hecha en la pieza: tantos perímetros como líneas de 0,4 le caben (dos en la de 0,8 de siempre)
        q = dict(k="hueca", w=min(8, max(2, round(float(info["wall"]) / 0.4 - 0.1))), t=0.6, b=0.6, r=15)      # (los tabiques de las juntas necesitan techo y suelo; el relleno sólo entra en ellos)
    elif info.get("structure") == "skeleton":
        q = dict(k="esqueleto", w=2, t=0.8, b=0.8, r=15)
    else:
        q = dict(k="maciza", w=2, t=0.8, b=0.8, r=15)
    thin = q["k"] in ("hueca", "esqueleto")
    q["z"] = SPEED if thin and (tall > 60 or material == "lwpla") else 0
    said = (info.get("orientation") or "") + " " + " ".join(info.get("notes") or [])
    lean = "inglete" in said                             # de pie sobre un inglete: nace inclinada
    # soportes, siempre desde la cama y nunca por dentro: sin cara plana debajo; o inclinada (cola en V) y con bastante en el aire; o maciza y con mucho en el aire;
    # o un trozo de fuselaje cerrado por arriba con una tapa ancha: por su boca abierta se sacan;
    # o una cáscara sin tabiques con una lengüeta que nace en el aire (cabinas y parabrisas; la de la cabina de pie sale ya sobre tres nervios a 45°: es un puente)
    # (el cubo de las ruedas queda 0,8 mm por encima de la cama; la cápsula de batería es un cajón boca abajo)
    # o un trozo que nace en el aire donde sí llega un soporte. Dentro de un ala o de una deriva cerradas no se puede: ahí lo arregla la forma de la pieza
    # (aircraft._boss), y la piel del fuselaje detrás del hueco del ala trae sus tiritas (aircraft.ties)
    # (o pegado a la cama y por fuera, aunque sea de un ala: la punta redonda de una cola en V, detrás de la ranura del mando, nace a 1,3 mm)
    # (`air` de un trozo de fuselaje trae también lo que sólo se apoya en un filo: véase filo)
    loose = any((g not in CLOSED and up > 1.2 and (a > 3 or up > 5)) or (z < 3 and up > 5) for z, up, _, _, a in air)
    q["s"] = int(tall > 3 and (loose or touch < max(6, 0.12 * tall) or ("ponle soportes" in said and (not lean or hang > 150)) or (not thin and hang > 200 and hang > 0.25 * shade)
                                or (g == "fuselage" and roof > 3500) or (g in ("canopy", "cowl", "nacelle", "duct") and roof > (80 if pid.startswith("canopy") else 10))))
    # borde: más ancho en lo que nace inclinado o es muy fino para su altura (un mando de 5 mm de grueso y 20 cm de alto)
    slim = tall > 20 * min((p.get("print_size") or p["head"].get("print_size") or [99, 99])[:2])
    q["h"] = 8 if lean or slim else 5 if q["s"] or (tall >= 40 and touch < 6 * tall) else 0
    if own:
        q["m"] = own
    if not p["fits_bed"]:
        q["f"] = 1
    return q


def _first(P, recs):
    """Dos piezas de verdad para probar: un mando hueco (paredes y peso; de los pequeños, uno que una báscula de cocina pese bien) y una llave o pieza maciza pequeña."""
    def pick(ok, least=1, most=1e9):
        L = [(max(0, least - q["x"]), q["x"], q["n"]) for q, r in zip(P, recs) if ok(q, r) and not q.get("s") and not q.get("f") and not q.get("m") and 1 <= q["x"] <= most]
        return [min(L)[2]] if L else []
    thin = pick(lambda q, r: q["k"] == "hueca" and r["group"] in ("aileron", "elevator", "elevon", "flap", "flaperon", "rudder"), 5, 25) or pick(lambda q, r: q["k"] == "hueca", 5)
    return thin + (pick(lambda q, r: r["id"].endswith("_key"), most=20) or pick(lambda q, r: q["k"] in ("fuerte", "maciza") and r["group"] != "wheel"))


def _nums(P, ok):
    L = [f"{q['n']:02d}" for q in P if ok(q)]
    return ", ".join(L)


def _text(d, P, recs, first):
    """El principio del LÉEME para cada programa: cómo se abre, qué trae puesto y qué se imprime primero."""
    lw = d["print"]["material"] == "lwpla"
    name = {"pla": "PLA", "petg": "PETG", "lwpla": "LW-PLA"}[d["print"]["material"]]
    by = {q["n"]: (q, r) for q, r in zip(P, recs)}
    thin = [q for q in P if q["k"] in ("hueca", "esqueleto")]
    two = " y ".join(f"{n:02d}" for n in first)
    weigh = []
    if first and by[first[0]][0]["k"] == "hueca":
        weigh = [f"   Pesa la {first[0]:02d}: deben ser unos {by[first[0]][0]['x']:.0f} g. " + (
            "Si pesa más, baja el flujo; si se ven huecos entre las líneas, súbelo." if lw else "Si pesa mucho más o menos, revisa el flujo del plástico.")]
    plastic = "   2. Elige tu impresora (boquilla de 0.4 mm) y tu plástico: " + name + "."
    foam = ["   LW-PLA (se espuma con el calor). Si tu programa no trae el tuyo, parte del PLA genérico y cambia dos números en la ventana del filamento:",
            f"   temperatura {LW['temp']} °C y flujo {LW['flow']:.2f}. Son un punto de partida: cada marca y cada impresora cambian.",
            "   Más temperatura espuma más: entonces baja el flujo. Si salen hilos, baja la temperatura de 5 en 5 °C antes de tocar la retracción."] if lw else []
    sup = _nums(P, lambda q: q["s"])
    ties = _nums(P, lambda q: by[q["n"]][1]["head"]["info"].get("ties"))      # (aircraft.ties)
    ties = [f"   Traen tiritas finas que cruzan el hueco del ala o de la cola: {ties}. Córtalas con un cúter antes de armar."] if ties else []
    led = _nums(P, lambda q: not q["s"] and "un soporte sólo bajo" in (by[q["n"]][1]["head"]["info"].get("orientation") or ""))      # (aircraft_build._ledge)
    petg = _nums(P, lambda q: q.get("m") == "petg")
    carry = ["   Cada pieza ya lleva sus ajustes: paredes, capas, relleno, borde, soportes y velocidad. Tu impresora y tu plástico no se tocan."]
    if sup:
        carry.append(f"   Llevan soportes (se quitan al terminar): {sup}.")
    if led:
        carry.append(f"   Pon tú un soporte en árbol, sólo bajo el saliente de detrás, donde acaba el mando: {led}.")
    carry += ties
    if any(q["k"] == "hueca" and q["g"] in ("wing", "wing2", "wing3", "htail", "vtail", "fuselage") for q in P):
        carry.append("   Si avisa de un voladizo en el ala o el fuselaje, sigue sin soportes: son los tabiques de dentro y se imprimen como un puente.")
    if petg:
        carry.append(f"   Va en PETG, en su propia placa: {petg}.")
    bed = " × ".join(f"{x / 10:g}" for x in d["print"]["bed"][:2])
    out_of = _nums(P, lambda q: q.get("f"))
    if out_of:
        carry.append(f"   ¡NO CABEN en tu cama!: {out_of}. Pon tu impresora en el taller o cambia el tamaño del avión, y vuelve a bajar las piezas.")
    orca = [f"   OrcaSlicer 2.5 o más nuevo: las piezas salen ya repartidas en sus placas, para una cama de {bed} cm. Con otra cama, pulsa «Organizar» (tecla A).",
            "   Bambu Studio y versiones viejas de Orca: salen fuera de la cama. Pulsa «Organizar» (tecla A) y se reparten solas, en otro orden que la lista de abajo.",
            "   Avisan de que el archivo no es suyo y sólo cargan la geometría: es normal, los ajustes de cada pieza sí entran.",
            "   Si el programa pregunta, ábrelo como proyecto, no como geometría."]
    sheet = ["   Ajustes para poner a mano (capa de 0.2 mm, boquilla de 0.4 mm):"]
    if thin:
        for w in sorted({q["w"] for q in P if q["k"] == "hueca"}):
            sheet.append(f"   - Piezas huecas ({_nums(P, lambda q: q['k'] == 'hueca' and q['w'] == w)}): {w} paredes, 3 capas arriba y abajo, 15 % de relleno, paredes a {SPEED} mm/s.")
        if any(q["k"] == "esqueleto" for q in P):
            sheet.append("   - En esqueleto (" + _nums(P, lambda q: q["k"] == "esqueleto") + "): 2 paredes, 4 capas arriba y abajo, 15 % de relleno.")
    sheet.append("   - Que llevan carga (" + _nums(P, lambda q: q["k"] == "fuerte" and q["w"] == 3) + "): 3 paredes, 4 capas arriba y abajo, 15 % de relleno."
                 if any(q["k"] == "fuerte" and q["w"] == 3 for q in P) else "")
    if any(q["w"] == 6 for q in P):
        sheet.append("   - Pata del tren (" + _nums(P, lambda q: q["w"] == 6) + "): 6 paredes, 6 capas arriba y abajo, 40 % de relleno, en PETG.")
    if any(q["r"] == 100 for q in P):
        sheet.append("   - Cuernos (" + _nums(P, lambda q: q["r"] == 100) + "): 100 % de relleno.")
    if any(q["k"] in ("maciza", "rueda") and q["r"] < 100 for q in P):
        sheet.append("   - Las demás (" + _nums(P, lambda q: q["k"] in ("maciza", "rueda") and q["r"] < 100) + "): 2 paredes, 4 capas arriba y abajo, 15 % de relleno.")
    for h in sorted({q["h"] for q in P if q["h"]}):
        sheet.append(f"   - Borde (brim) de {h} mm por fuera: {_nums(P, lambda q: q['h'] == h)}.")
    sheet.append(f"   - Soportes, sólo desde la cama: {sup}." if sup else "   - Las demás no necesitan soportes." if led else "   - Ninguna pieza necesita soportes.")
    if led:
        sheet.insert(-1, f"   - Un soporte en árbol, sólo bajo el saliente de detrás, donde acaba el mando: {led}.")
    sheet += ties
    sheet = [x for x in sheet if x]
    done = "   4. Pulsa «Laminar» e imprime placa por placa."
    out = {"orca": ["   1. Abre el archivo .3mf con OrcaSlicer o Bambu Studio.", plastic, "   3. Revisa las placas: cada pieza ya está girada.", done, "", *orca, "", *carry],
           "prusa": ["   1. Abre el archivo .3mf con PrusaSlicer (Archivo › Abrir proyecto).", plastic, "   3. Revisa las camas: cada pieza ya está girada.", done, "",
                     "   Si pide pasar al modo avanzado, di que sí: ahí están los ajustes de cada pieza.",
                     f"   PrusaSlicer 2.9 o más nuevo enseña todas las camas, para una de {bed} cm. En uno más viejo o con otra cama, pulsa «Organizar» (tecla A).", "", *carry],
           "otro": ["   1. Abre las piezas en tu programa: cada archivo ya viene girado.", plastic, "   3. Pon los ajustes de aquí abajo.", done, "", *sheet]}
    test = {k: [f"   Para probar, imprime primero las piezas {two}." if k == "otro" else f"   Para probar, imprime primero la placa 1: piezas {two}.", *weigh] if two else [] for k in out}
    return {k: [START, *v, "", *test[k], *([""] + foam if foam else []), END] for k, v in out.items()}


def plan(d, recs, files):
    """recs: registros de aircraft_build (en orden); files: {id: {"stl": bytes, …}}. Sin STL no hay plan (None)."""
    if any("stl" not in files.get(r["id"], {}) for r in recs):
        return None
    mat = d["print"]["material"]
    P = []
    for n, r in enumerate(recs, 1):
        s = files[r["id"]]["stl"]
        air = born(s) + (filo(np.frombuffer(s, STL, -1, 84)["v"].astype(float)) if r["group"] == "fuselage" else [])
        q = settings(r, mat, measure(s), air)
        P.append({"n": n, "g": r["group"], **{k: v for k, v in q.items() if v or k in "wtbr"}, "x": round(float(r["mass_g"]), 1)})
        P[-1].setdefault("s", 0), P[-1].setdefault("h", 0), P[-1].setdefault("z", 0)
    first = _first(P, recs)
    return {"v": VERSION, "mat": mat, "cama": [float(x) for x in d["print"]["bed"]], "primero": first, "piezas": P, "leeme": _text(d, P, recs, first)}


def advice(txt):
    """LÉEME de un ZIP sin STL (sólo STEP): sin plan, pero con el consejo del ala hueca bien (ver readme)."""
    return txt.replace(", 0 % de relleno y sin capas superiores/inferiores extra.", ", 3 capas arriba y abajo y 15 % de relleno.").replace("en diagonal; 0 % de relleno.", "en diagonal; 3 capas arriba y abajo y 15 % de relleno.")


def readme(txt, pl):
    """LÉEME con el principio para quien usa las piezas sueltas (Cura y los demás), justo antes de la lista de piezas. Los consejos viejos de paredes y relleno se
    quitan: decían «0 % de relleno y sin capas arriba y abajo», y así el laminador se salta los tabiques (medido: un ala de 76 cm³ salía de 51)."""
    old = ("   - Ala hueca: pared de", "   - Ala geodésica: piel de", "   - Piezas macizas: 2 per", "   - Las piezas apoyadas sobre su cara de corte no", "   - Imprime primero una junta de prueba")
    L = [x for x in txt.split("\r\n") if not x.startswith(old)]
    for i, x in enumerate(L):
        if "CONSEJOS DE IMPRESIÓN" in x:
            L.insert(i + 1, "   - Los ajustes de cada pieza están arriba, en «EMPIEZA AQUÍ».")
            L.insert(i + 2, "   - Prueba la primera junta antes de seguir: si aprieta o baila, cambia la holgura en el taller y vuelve a bajar las piezas.")
            break
    txt = "\r\n".join(L)
    at = txt.index("1) PIEZAS")
    return txt[:at] + "\r\n".join(pl["leeme"]["otro"]) + "\r\n\r\n" + txt[at:]


def translate(pl, T):
    """El plan en otro idioma (lo llama i18n.zip_out)."""
    pl["leeme"] = {k: [T(x) for x in v] for k, v in pl["leeme"].items()}
    return pl
