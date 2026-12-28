"""Prueba de «Trazar en la plancha» (tracelab.js, tracedraw.js) con Chrome sin ventana y ratón/dedo/teclado de verdad.
Uso: python3 test_trace_ui.py [URL] [--shots CARPETA] [--port N] [--design trainer] [prueba…]    (por defecto http://127.0.0.1:8073/avion y todas)
Pruebas: entrada antes numeros cobertura seguir tamanos lineas red doblar hoja errores cambios movil dedos numeros_doblado · No arranca ningún servidor."""
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from ui_cdp import Page  # noqa: E402

args = sys.argv[1:]


def opt(k, d=None):
    if k in args:
        i = args.index(k)
        v = args[i + 1]
        del args[i:i + 2]
        return v
    return d


SH, PORT, DES = opt("--shots"), int(opt("--port", "9472")), opt("--design", "trainer")
URL = next((a for a in args if a.startswith("http")), "http://127.0.0.1:8073/avion")
WHAT = [a for a in args if not a.startswith("http")]
if SH:
    os.makedirs(SH, exist_ok=True)
ok = bad = 0
F = "window.plane.trace."


def chk(c, msg):
    global ok, bad
    if c:
        ok += 1
    else:
        bad += 1
        print("  ✗", msg, flush=True)


def st():
    return p.js(f"return {F}state()")


def do(code):
    return p.js(f"return await {F}{code}")


def shot(n):
    if SH:
        time.sleep(0.25)
        p.shot(os.path.join(SH, n + ".png"))


def ready(t=90):
    return p.wait(f"{F}state().total > 0 && !{F}state().loading", t)


def load(name=DES):
    d = json.load(open(os.path.join(HERE, "designs", name + ".json")))["designs"]["def"]
    p.key("Escape")
    p.js(f"window.plane.load({json.dumps(d)}); window.plane.method('foamboard'); return 1")
    p.settle(500)
    p.js("document.querySelectorAll('.toast button').forEach((b) => b.click()); return 1")


def fresh(**kw):
    """abre el trazado desde cero, ya en la plancha"""
    p.js(f"{F}close(); localStorage.removeItem('mech3d.plane.trace.done'); return 1")
    o = dict(units="cm", corner="bl", rot=0, board="white", grid=10, sheet=[500, 700], thickness=5, round="easy")
    o.update(kw)
    do(f"setup({json.dumps(o)})")
    do("open()")
    chk(ready(), "llegan las medidas")
    do("start()")


# ------------------------------------------------------------------ pruebas
def t_entrada():
    """tarjetas «¿Cómo quieres hacerlo?», botón sobre el avión, paso «Planos», Esc y volver a como estaba"""
    p.key("Escape")
    time.sleep(0.3)
    p.js("window.plane.method('print3d'); return 1")
    p.settle(300)
    chk(p.js("return getComputedStyle(document.querySelector('#trace-open')).display") == "none", "en impresora 3D no sale el botón")
    p.click('[data-fab="foamboard"]')
    p.settle(500)
    chk(p.js("return [...document.querySelectorAll('#trace-how .how button b')].map(b => b.innerText).join('|')").startswith("Regla"), "al elegir Foamboard salen las dos tarjetas, primero trazar")
    shot("entrada")
    p.click('#trace-how [data-fa="view2d"]')
    p.settle(500)
    chk(p.js("return window.plane.stepId()") == "foam-plans" and p.js("return window.plane.plansView().open"), "«Imprimir plantillas» lleva a los planos")
    chk(p.js("return document.querySelector('#step-body details, #step-body .sec').innerText.includes('Regla')"), "en «Planos», lo primero son las tarjetas")
    p.click('#step-body [data-fa="trace"]')
    chk(ready() and st()["view"] == "setup", "la tarjeta abre el trazado")
    p.key("Escape")
    chk(not st()["open"] and p.js("return document.querySelector('#trace').hidden && !document.body.classList.contains('trace-on')"), "Esc cierra")
    p.js("window.plane.step(0); return 1")
    p.settle(300)
    p.click("#trace-open")
    chk(st()["open"], "el botón sobre el avión abre")
    p.key("Escape")


def t_antes():
    """plancha, color, grosor y medida propia; se vuelve a calcular y dice cuántas comprar"""
    load()
    p.click("#trace-open")
    chk(ready(), "calcula")
    a = p.js(f"return {F}data()")
    p.click('[data-size="1"]')
    time.sleep(0.5)
    chk(ready() and p.js(f"return {F}data().sheet.w") == 700, "70 × 100")
    b = p.js(f"return {F}data()")
    chk(b["count"] <= a["count"] and p.js("return document.querySelector('.tr-n').innerText") == str(b["count"]), f"planchas que hay que comprar: {a['count']} → {b['count']}")
    p.click('[data-board="black"]')
    time.sleep(0.5)
    ready()
    p.click('[data-th="3"]')
    time.sleep(0.5)
    ready()
    d = p.js(f"return {F}data()")
    chk(d["board"] == "black" and d["thickness"] == 3, "negra y de 3 mm")
    chk(re.search("blanc", " ".join(t["text"] for t in d["tools"]).lower()), "con plancha negra pide algo que marque en blanco")
    shot("antes_negra")
    p.click('[data-size="x"]')
    for i, v in ((0, "61"), (1, "92")):
        p.click(f'[data-cust="{i}"]', clicks=3)
        p.type(v)
        p.key("Tab")
        time.sleep(0.6)
        ready()
    chk(p.js(f"return [{F}data().sheet.w, {F}data().sheet.h]") == [610, 920], "medida propia 61 × 92")
    p.js("const e = document.querySelector('[data-cust=\"1\"]'); e.value = '91.5'; e.dispatchEvent(new Event('change', {bubbles: true})); return 1")
    time.sleep(0.6)
    chk(ready() and p.js(f"return {F}data().sheet.h") == 915, "con decimales: 91,5")
    p.key("Escape")


def nums(pt):
    """las medidas de un punto, leídas del texto de la página: [(mm, lado)]"""
    out = []
    for b, s in pt:
        if "esquina" in b:
            return [(0, None)]
        if "borde" in b:
            out.append((0, {"izquierdo": "left", "derecho": "right", "arriba": "top", "abajo": "bottom"}[b.split()[-1]]))
        else:
            out.append((float(b.replace("cm", "").replace(",", ".")) * 10, {"izquierda": "left", "derecha": "right", "arriba": "top", "abajo": "bottom"}[s.split()[-1]]))
    return out


def t_numeros():
    """lo que se lee = lo que se ve = lo que mandó el servidor, con las 4 esquinas, las 4 vueltas y de cerca o entera"""
    fresh()
    D = p.js(f"return {F}data()")
    S = p.js(f"return {F}script()")
    n = err = 0
    combos = [(c, r) for c in ("bl", "br", "tl", "tr") for r in (0, 1, 2, 3)]
    for si, s in enumerate(S):
        items = {i["id"]: {q["id"]: q for q in i["points"]} for i in D["sheets"][si]["items"]}
        marks = [i for i, m in enumerate(s) if m["kind"] == "mark"]
        do(f"sheet({si + 1})")
        for k, i in enumerate(marks[::max(1, len(marks) // 16)]):
            c, rot = combos[(k * 5 + si) % 16]
            do(f"setup({{corner: '{c}', rot: {rot}}})")
            do(f"step({i + 1})")
            R = p.js("""const V = document.querySelector('.tr-svg'), g = V.getBoundingClientRect(), b = V.querySelector(':scope > rect').getBoundingClientRect(), svg = V.innerHTML;
                const dots = [...V.querySelectorAll('circle[fill="none"]')].filter(q => !q.closest('g[clip-path]')).map(q => [+q.getAttribute('cx') + g.left, +q.getAttribute('cy') + g.top]);
                return {b: [b.left, b.top, b.right, b.bottom], dots, pts: [...document.querySelectorAll('.tr-pt')].map(q => [...q.querySelectorAll('.tr-m')].map(m => [m.querySelector('b').innerText, (m.querySelector('span') || {}).innerText || '']))};""")
            sh, m = D["sheets"][si], s[i]
            L, Tp, Rr, B = R["b"]
            scale = (Rr - L) / (sh["w"] if rot % 2 == 0 else sh["h"])
            chk(len(R["pts"]) == len(m["points"]) == len(R["dots"]), f"plancha {si + 1} paso {i + 1}: {len(R['pts'])} medidas, {len(R['dots'])} puntos")
            for pid, txt in zip(m["points"], R["pts"]):
                q, N = items[m["item"]][pid], nums(txt)
                want = sorted([q["x"] if c[1] == "l" else sh["w"] - q["x"], q["y"] if c[0] == "b" else sh["h"] - q["y"]])
                got = sorted(v for v, _ in N) if len(N) == 2 else [0, 0]
                n += 1
                if max(abs(a - b) for a, b in zip(want, got)) > 0.06:
                    err += 1
                    print("    ", c, rot, m["item"], pid, want, txt)
                if len(N) == 2:                                        # y además coincide con dónde se dibuja el punto, medido en píxeles
                    def seen(xy):
                        return max(abs({"left": xy[0] - L, "right": Rr - xy[0], "top": xy[1] - Tp, "bottom": B - xy[1]}[sd] / scale - v) for v, sd in N)
                    d = min(seen(xy) for xy in R["dots"])
                    if d > 0.6:
                        err += 1
                        print("     dibujo", c, rot, m["item"], pid, N, round(d, 1))
    chk(err == 0 and n > 20, f"{err} puntos mal de {n}")
    print(f"  {n} puntos leídos de la pantalla y comparados con el servidor y con el dibujo", flush=True)
    do("setup({corner: 'bl', rot: 0, units: 'mm'})")
    do(f"step({next(i for i, m in enumerate(p.js(f'return {F}script()')[st()['sheet'] - 1]) if m['kind'] == 'mark') + 1})")
    chk("mm" in p.js("return document.querySelector('.tr-b').innerText"), "en milímetros")
    do("setup({units: 'in'})")
    chk("″" in p.js("return document.querySelector('.tr-b').innerText"), "en pulgadas")
    do("setup({units: 'cm'})")


def t_cobertura():
    """nada se queda sin decir: todos los puntos, líneas y curvas de cada pieza que se mide salen al marcar, y todos los cortes salen al cortar"""
    for name in [DES] + [x for x in ("fw_zagi", "biplane", "jet_edf") if x != DES]:
        load(name)
        fresh()
        D, S = p.js(f"return {F}data()"), p.js(f"return {F}script()")
        miss, done_cut = [], {}
        for sh, s in zip(D["sheets"], S):                              # todo lo que alguien corta en cada plancha (para los cortes compartidos)
            P = {it["id"]: ({q["id"]: q for q in it["points"]}, {x["id"]: x for x in it["lines"]}) for it in sh["items"]}
            for m in s:
                for e in m["els"] if m["phase"] == "cortar" else []:
                    x = P[m["item"]][1].get(e)
                    if x and x.get("from"):
                        done_cut.setdefault(sh["n"], []).append([(P[m["item"]][0][x[k]]["x"], P[m["item"]][0][x[k]]["y"]) for k in ("from", "to")])

        def covered(n, a, b):
            """los dos extremos y el centro de la raya caen en cortes que sí se piden"""
            def near(q):
                for (x0, y0), (x1, y1) in done_cut.get(n, []):
                    L2 = (x1 - x0) ** 2 + (y1 - y0) ** 2 or 1
                    t = max(0, min(1, ((q[0] - x0) * (x1 - x0) + (q[1] - y0) * (y1 - y0)) / L2))
                    if (x0 + t * (x1 - x0) - q[0]) ** 2 + (y0 + t * (y1 - y0) - q[1]) ** 2 < 1:
                        return True
            return all(near((a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u)) for u in (0.02, 0.5, 0.98))
        for sh, s in zip(D["sheets"], S):
            for it in sh["items"]:
                M = [m for m in s if m["item"] == it["id"]]
                pts = {q for m in M if m["kind"] == "mark" for q in m["points"]}
                drawn = {e for m in M if m["phase"] == "marcar" for e in m["els"]}
                cut = {e for m in M if m["phase"] != "marcar" for e in m["els"]}
                need = set(it["anchors"]) if it["how"] == "template" else {q["id"] for q in it["points"] if not q.get("opt")}
                shared = {x["id"] for x in it["lines"] if x.get("shared")}
                els = [x for x in it["lines"] + it["curves"] if not x.get("edge") and not x.get("opt")]
                a, b, c = need - pts, {x["id"] for x in els} - drawn - shared, {x["id"] for x in els if x["type"] != "pencil"} - cut
                XY = {q["id"]: (q["x"], q["y"]) for q in it["points"]}
                c = {x["id"] for x in els if x["id"] in c and not (x["id"] in shared and covered(sh["n"], XY[x["from"]], XY[x["to"]]))}
                if a or b or c:
                    miss.append((it["id"], it["how"], sorted(a), sorted(b), sorted(c)))
        chk(not miss, f"{name}: falta decir algo en {len(miss)} piezas: {miss[:3]}")
        print(f"  {name}: {D['count']} planchas, {sum(len(x['items']) for x in D['sheets'])} piezas, {sum(len(x) for x in S)} indicaciones", flush=True)
        # cada clase de indicación se dibuja y se lee
        seen = set()
        for si, s in enumerate(S):
            for i, m in enumerate(s):
                k = (m["kind"], m["phase"])
                if k in seen:
                    continue
                seen.add(k)
                do(f"sheet({si + 1})")
                do(f"step({i + 1})")
                t = p.js("return document.querySelector('.tr-say').innerText + document.querySelector('.tr-svg').innerHTML")
                chk(not re.search(r"undefined|NaN|\[object|null", t), f"{name} {k}: texto o dibujo roto: {re.findall(r'.{30}(?:undefined|NaN|.object|null).{20}', t)[:2]}")
                shot(f"c_{name}_{m['kind']}_{m['phase']}")
    load()


def t_seguir():
    """botón grande, «Hecho», atrás, teclas, progreso y que se recuerde al recargar"""
    load()
    fresh()
    n = st()["steps"]
    p.click(".tr-ok")
    p.click(".tr-ok")
    q = st()
    chk(q["step"] == 3 and q["marked"] == 2, f"dos toques: paso {q['step']}, {q['marked']} hechos")
    p.click(".tr-next")
    chk(st()["step"] == 4 and st()["marked"] == 2, "▶ pasa sin marcar")
    p.click(".tr-prev")
    p.click(".tr-chk input")
    chk(st()["marked"] == 3 and st()["step"] == 3, "casilla «Hecho»")
    p.key("ArrowRight")
    p.key("ArrowLeft")
    chk(st()["step"] == 3, "flechas")
    p.js("document.querySelector('#trace').focus(); return 1")
    p.key("Enter")
    chk(st()["step"] == 4 and st()["marked"] == 3, "Intro = hecho y siguiente")
    first = p.js(f"return {F}data().sheets[0].items[0].id")
    do(f"done({json.dumps(first)})")
    chk(st()["done"] == 1 and "1 de" in p.js("return document.querySelector('.tr-count').innerText"), "progreso «1 de N»")
    p.click(".tr-count")
    chk(p.js("return document.querySelectorAll('.tr-pc .tr-pm svg').length") > 5, "lista con miniaturas")
    shot("lista")
    p.click(".tr-ls .tr-pc:nth-child(3) .tr-pm")
    a = st()
    chk(a["piece"] == p.js(f"return {F}data().pieces.filter(q => q.how !== 'buy')[2].id") and not a["list"], "tocar una pieza de la lista lleva a ella")
    do("sheet(1)")
    do(f"step({n})")
    p.click(".tr-ok")
    chk(st()["fin"] and "terminar" in p.js("return document.querySelector('.tr-say').innerText"), "al final avisa de lo que falta")
    for it in p.js(f"return {F}data().sheets.flatMap(s => s.items.map(i => i.id))"):
        do(f"done({json.dumps(it)})")
    do(f"step({n})")
    p.click(".tr-ok")
    s1 = st()
    chk(s1["done"] == s1["total"] and "piezas cortadas" in p.js("return document.querySelector('.tr-say').innerText"), "final: todo cortado")
    shot("final")
    m = s1["marked"]
    p.goto(URL)
    p.key("Escape")
    time.sleep(0.4)
    p.click("#trace-open")
    chk(ready() and st()["marked"] == m, f"se recuerda al recargar ({st()['marked']} de {m})")
    chk("Seguir" in p.js("return document.querySelector('.tr-start').innerText"), "«Seguir donde lo dejé»")
    p.click('[data-t="reset"]')
    chk(st()["marked"] == 0, "«Empezar de cero»")
    p.key("Escape")


def t_tamanos():
    """1280, 1024, 777 y móvil: todo dentro, botones de 44 px o más, sin desplazar a los lados y número grande"""
    load()
    fresh()
    for w, h, touch in ((1280, 800, False), (1024, 768, True), (777, 1000, True), (390, 844, True), (844, 390, True)):
        p.size(w, h, touch)
        time.sleep(0.4)
        for mesa in (False, True):
            do(f"mesa({'true' if mesa else 'false'})")
            time.sleep(0.3)
            for k in ("mark", "join", "cut"):
                i = next(i for i, m in enumerate(p.js(f"return {F}script()")[0]) if m["kind"] == k)
                do("sheet(1)")
                do(f"step({i + 1})")
                out = p.js("""const vis = e => e.offsetParent && getComputedStyle(e).visibility !== 'hidden';
                    const a = [...document.querySelectorAll('#trace button, #trace input')].filter(e => vis(e) && !e.closest('.tr-say') && !e.closest('.tr-tabs')).map(e => [e.dataset.t || e.className, e.getBoundingClientRect(), e.scrollWidth > e.clientWidth + 1]).filter(([t, b, o]) => b.left < -1 || b.right > innerWidth + 1 || b.bottom > innerHeight + 1 || (b.height < 43.5 || b.width < 43.5) || o).map(([t, b, o]) => t + ' ' + [b.left, b.right, b.bottom, b.width, b.height].map(Math.round) + (o ? ' texto cortado' : ''));
                    const s = document.querySelector('.tr-say'); if (s.scrollWidth > s.clientWidth + 1) a.push('indicación más ancha que su hueco ' + s.scrollWidth + '>' + s.clientWidth); return a;""")
                chk(not out, f"{w}×{h} mesa={mesa} {k}: {out}")
                shot(f"t{w}{'m' if mesa else ''}_{k}")
                if k == "mark":
                    f = p.js("const e = [...document.querySelectorAll('.tr-m:not(.e) b')][0]; return e ? parseFloat(getComputedStyle(e).fontSize) : 0")
                    print(f"  {w}×{h}{' mesa' if mesa else ''}: número de {f:.0f} px", flush=True)
                    chk(f >= (30 if not mesa else 36), f"{w} mesa={mesa}: número de {f} px")
        do("mesa(false)")
        do("close()")
        do("open()")
        ready()
        chk(p.js("const s = document.querySelector('.tr-setup'); return s.scrollWidth <= s.clientWidth + 1"), f"{w}: la primera pantalla no se sale")
        shot(f"t{w}_antes")
        do("start()")
    # dedo: arrastrar y pellizcar no cambian de pieza; tocar otra pieza, sí
    p.size(1024, 768, True)
    time.sleep(0.4)
    r = p.rect(".tr-stage")
    p.click('[data-t="zin"]')
    time.sleep(0.2)
    a = st()
    p.touch_drag(r[0], r[1], r[0] - 80, r[1] - 40)
    time.sleep(0.2)
    chk(st()["item"] == a["item"] and st()["zoom"] > 1, "arrastrar con el dedo sólo mueve")
    p.size(1280, 800)


def t_lineas():
    """cada tipo de línea se distingue en blanco y en negro, también sin color"""
    R = p.js("""const D = await import('/static/plane/tracedraw.js?v=1'); const L = (h) => { const c = [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16) / 255).map(v => v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4); return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]; };
        const out = []; for (const b of ['white', 'black']) for (const k of Object.keys(D.KINDS)) { const x = L(D.colorOf(k, b)), y = L(D.inkOf(b).sheet), s = D.strokePath('M0 0L9 0', k, b, 'on'); out.push([b, k, (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05), (s.match(/stroke-dasharray="([^"]*)"/) || [])[1] || 'continua', (s.match(/stroke-width="([^"]*)"/) || [])[1]]); } return out;""")
    for b, k, c, d, w in R:
        chk(c >= 4.5, f"{b} {k}: contraste {c:.1f}")
    print("  contraste mínimo:", round(min(x[2] for x in R), 1), flush=True)
    W = {k: (d, w) for b, k, c, d, w in R if b == "white" and k != "bevel"}   # (el bisel lleva además triángulos)
    chk(len(set(W.values())) == len(W), f"dibujos distintos sin mirar el color: {W}")


def t_red():
    """una vez cargado no hace falta internet"""
    load()
    p.ws.call("Browser.grantPermissions", permissions=["wakeLockScreen"])     # (Chrome sin ventana lo niega si no se le da)
    fresh()
    p.ws.call("Network.emulateNetworkConditions", offline=True, latency=0, downloadThroughput=0, uploadThroughput=0)
    n0 = len(p.failed)
    e0 = len(p.errors)
    for i in range(1, st()["steps"] + 1, 9):
        do(f"step({i})")
    do("mesa(true)")
    do("mesa(false)")
    p.click(".tr-count")
    p.click(".tr-count")
    chk(p.js(f"return {F}measures().length") > 5000, "la hoja de medidas se hace sin internet")
    chk(len(p.failed) == n0 and len(p.errors) == e0, f"sin peticiones ni errores sin internet: {p.errors[e0:e0 + 2]}")
    p.ws.call("Network.emulateNetworkConditions", offline=False, latency=0, downloadThroughput=-1, uploadThroughput=-1)
    w = p.js("return !!navigator.wakeLock")
    chk(st()["wake"] or not w, f"pantalla encendida: pedida={st()['wake']}, el navegador sabe={w}")
    print(f"  pantalla siempre encendida: {st()['wake']} (navegador con Wake Lock: {w})", flush=True)


def t_doblar():
    """«Ver cómo se dobla y dónde va» y volver al mismo paso"""
    load()
    fresh()
    pc = p.js(f"return {F}data().pieces.find(q => q.how === 'trace').id")
    s = p.js(f"return {F}script()")
    i = max(i for i, m in enumerate(s[0]) if m["item"] and m["item"].startswith(pc + ".") and m["kind"] == "cut")
    do("sheet(1)")
    do(f"step({i + 1})")
    a = st()
    p.click(".tr-fold")
    chk(p.wait("window.plane.fold.state().open && !window.plane.fold.state().loading", 90), "se abre el doblado")
    chk(p.wait("!!window.plane.fold.state().solo", 20), f"con la pieza sola ({p.js('return window.plane.fold.state().solo')})")
    chk(not st()["visible"], "el trazado se aparta")
    shot("doblar")
    p.click(".tr-back")
    b = st()
    chk(b["visible"] and b["step"] == a["step"] and not p.js("return window.plane.fold.state().open"), "«Volver a trazar» vuelve al mismo paso")


def t_hoja():
    """hoja de medidas: una página por plancha, con todos los puntos medidos"""
    load()
    fresh()
    h, D = p.js(f"return {F}measures()"), p.js(f"return {F}data()")
    chk(h.count("<article>") == len(D["sheets"]), "una página por plancha")
    miss = 0
    for sh, art in zip(D["sheets"], h.split("<article>")[1:]):
        for it in sh["items"]:
            for q in it["points"]:
                if it["how"] == "template" and q["id"] not in it["anchors"]:
                    continue
                row = "<tr><td><b>%s</b></td><td>%s cm</td><td>%s cm</td></tr>" % (q["id"], *(("%.1f" if abs(v - round(v)) < 0.05 else "%.2f") % (v / 10) for v in (q["x"], q["y"])))
                miss += row.replace(".", ",") not in art
    chk(miss == 0, f"faltan {miss} puntos en la hoja")
    if SH:
        open(os.path.join(SH, "hoja.html"), "w").write(h)


def t_errores():
    """si el servidor falla, se dice y se puede repetir; si cambia el avión, se vuelve a calcular"""
    load()
    p.js(f"{F}close(); window._f = window.fetch; window.fetch = (u, o) => String(u).includes('/foam/trace') ? Promise.resolve(new Response('{{\"detail\":\"prueba de error\"}}', {{status: 500}})) : window._f(u, o); return 1")
    do("setup({thickness: 6})")
    do("open()")
    chk("prueba de error" in p.js("return document.querySelector('.tr-r').innerText") and p.js("return document.querySelector('[data-t=start]').disabled"), "el error se lee y no deja empezar")
    shot("error")
    p.js("window.fetch = window._f; return 1")
    p.click('[data-t="retry"]')
    chk(ready() and not st()["error"], "«Probar otra vez» funciona")
    a = p.js(f"return {F}data().hash")
    p.js("window.plane.set('wing.span', 960); return 1")
    chk(p.wait(f"{F}data() && {F}data().hash !== {json.dumps(a)} && !{F}state().loading", 60), "si cambia el avión, medidas nuevas")
    do("setup({thickness: 5})")
    do("close()")


def t_cambios():
    """a media faena: otro color no borra lo hecho; otra plancha, otro grosor u otro avión son otro plan (se avisa y no se aplica lo guardado); al volver, sigue todo"""
    load()
    fresh()
    txt = lambda: p.js("return document.querySelector('.tr-r').innerText")
    first = p.js(f"return {F}data().sheets[0].items[0].id")
    do(f"done({json.dumps(first)})")
    a, m = p.js(f"return {F}data().plan"), st()["marked"]
    chk(a and m > 0 and st()["done"] == 1, "una pieza hecha")
    do("setup({board: 'black'})")
    chk(ready() and p.js(f"return {F}data().plan") == a and st()["marked"] == m, "otro color: mismo plan y mismo progreso")
    for o, back2 in (("{sheet: [700, 1000]}", "{sheet: [500, 700]}"), ("{thickness: 3}", "{thickness: 5}"), ("{round: 'exact'}", "{round: 'easy'}")):
        do(f"start()")
        do(f"setup({o})")
        chk(ready() and p.js(f"return {F}data().plan") != a and st()["marked"] == 0, f"{o}: plan nuevo, sin progreso ajeno")
        chk(st()["view"] == "setup" and "Medidas nuevas" in txt(), f"{o}: se avisa ({st()['view']})")
        do(f"setup({back2})")
        chk(ready() and st()["marked"] == m and "Medidas nuevas" not in txt(), f"{back2}: vuelve lo de antes")
    do("start()")
    p.js("window.plane.set('wing.span', 960); return 1")
    chk(p.wait(f"{F}data() && {F}data().plan !== {json.dumps(a)} && !{F}state().loading", 90), "cambia el avión con la plancha abierta: medidas nuevas")
    chk(st()["marked"] == 0 and st()["view"] == "setup" and "Medidas nuevas" in txt(), "se avisa y se vuelve a la primera pantalla")
    shot("otro_plan")
    p.goto(URL)                                                     # otro día, con el avión ya cambiado
    p.key("Escape")
    time.sleep(0.4)
    do("open()")
    chk(ready() and (st()["marked"] == m or st()["marked"] == 0 and "Medidas nuevas" in txt()), "al recargar tampoco se aplica lo de otro plan")
    do("close()")


def t_movil():
    """abierto directamente en un móvil: los dos botones a mano en los 5 pasos, y la ventana mide lo que la pantalla (no se corta por la derecha)"""
    p.size(390, 844, True)
    p.goto(URL)
    load()
    for k in range(5):
        p.js(f"window.plane.step({k}); return 1")
        p.settle(400)
        for sel in ("#trace-open", ".fold-open") if k < 4 else ("#step-body [data-fa=trace]", "#step-body [data-fa=fold]"):        # (en «Planos» el dibujo ocupa ese sitio: están en su panel)
            r = p.js(f"const e = document.querySelector('{sel}'); e.scrollIntoView({{ block: 'center' }}); const b = e.getBoundingClientRect(), t = document.elementFromPoint(b.left + b.width / 2, b.top + b.height / 2); return [b.width, b.height, t === e || e.contains(t)]")
            chk(r[0] > 100 and r[1] >= 44 and r[2], f"paso {k + 1}: {sel} a la vista {r}")
    fresh()
    for w, h in ((390, 844), (360, 740)):
        p.size(w, h, True)
        time.sleep(0.4)
        r = p.js("return [innerWidth, document.querySelector('#trace').getBoundingClientRect().width]")
        chk(r == [w, w], f"{w} px: la ventana mide {r}")
        shot(f"movil{w}")
    do("close()")
    p.size(1280, 800)
    p.settle(300)
    chk(p.js("return document.querySelector('#left').getBoundingClientRect().width") > 200, "al volver, los paneles siguen en su sitio")


def t_dedos():
    """pellizcar acerca y aleja sin cambiar de pieza; «Marcar también lo opcional» añade pasos y no borra lo hecho"""
    load()
    p.size(1024, 768, True)
    fresh()
    do("step(2)")
    r, a = p.rect(".tr-stage"), st()
    def two(d):
        return [{"x": r[0] - d, "y": r[1], "id": 1}, {"x": r[0] + d, "y": r[1], "id": 2}]
    def pinch(d0, d1):
        p.ws.call("Input.dispatchTouchEvent", type="touchStart", touchPoints=two(d0))
        for k in range(1, 9):
            p.ws.call("Input.dispatchTouchEvent", type="touchMove", touchPoints=two(d0 + (d1 - d0) * k / 8))
            time.sleep(0.03)
        p.ws.call("Input.dispatchTouchEvent", type="touchEnd", touchPoints=[])
        time.sleep(0.2)
    pinch(40, 160)
    b = st()
    chk(b["zoom"] > a["zoom"] * 1.8 and b["item"] == a["item"] and b["step"] == a["step"], f"separar los dedos acerca: {a['zoom']:.1f} → {b['zoom']:.1f}")
    pinch(160, 30)
    chk(st()["zoom"] < b["zoom"] / 1.8, f"juntarlos aleja: {st()['zoom']:.1f}")
    p.size(1280, 800)
    n, m = sum(len(s) for s in p.js(f"return {F}script()")), st()["marked"]
    do("setup({extra: true})")
    p.js(f"{F}close(); return 1")
    p.click("#trace-open")
    p.click('[data-t="start"]')
    p.click('.tr-top [data-t="menu"]')
    on = p.js("return document.querySelector('[data-opt=\"extra\"]').checked")
    if on:
        p.click('[data-opt="extra"]')
    p.click('[data-opt="extra"]')
    S = p.js(f"return {F}script()")
    opt = [(i, j) for i, s in enumerate(S) for j, q in enumerate(s) if ".o" in q["key"]]
    chk(len(opt) > 5 and sum(len(s) for s in S) == n + len(opt), f"lo opcional añade {len(opt)} pasos a {n}")
    for i, j in opt[:12]:
        do(f"sheet({i + 1})")
        do(f"step({j + 1})")
        chk(not re.search(r"undefined|NaN|\[object", p.js("return document.querySelector('.tr-say').innerText + document.querySelector('.tr-svg').innerHTML")), "paso opcional roto")
    shot("opcional")
    p.key("Escape")
    do("setup({extra: false})")


def t_numeros_doblado():
    """la pieza 7 de aquí es la 7 del taller de doblado"""
    for name in (DES, "biplane"):
        load(name)
        fresh()
        T = {q["id"]: q["num"] for q in p.js(f"return {F}data().pieces.map(q => ({{id: q.id, num: q.num}}))")}
        do("close()")
        p.js("window.plane.fold.open(); return 1")
        chk(p.wait("window.plane.fold.state().open && !window.plane.fold.state().loading && !!window.plane.fold.data()", 120), f"{name}: se abre el doblado")
        G = {q["id"]: q["num"] for q in p.js("return window.plane.fold.data().parts.map(q => ({id: q.id, num: q.num}))")}
        dif = {k: (v, G.get(k)) for k, v in T.items() if k in G and G[k] != v}
        chk(not dif and len(set(T) & set(G)) > 0.8 * len(T), f"{name}: números distintos {dif}; en común {len(set(T) & set(G))} de {len(T)}")
        print(f"  {name}: {len(set(T) & set(G))} piezas con el mismo número (de {len(T)})", flush=True)
        p.js("window.plane.fold.close(); return 1")
    load()


ALL = [k[2:] for k in list(globals()) if k.startswith("t_")]
t00 = time.time()
p = Page(URL, 1280, 800, cport=PORT)
try:
    for k in WHAT or ALL:
        t0, b0 = time.time(), bad
        if k not in ("entrada", "lineas") and k == (WHAT or ALL)[0]:
            load()
        try:
            globals()["t_" + k]()
        except Exception as e:                                        # (una prueba rota no tapa las demás)
            chk(False, f"{k}: {type(e).__name__} {str(e)[:300]}")
        print(f"{'✓' if bad == b0 else '✗'} {k} ({time.time() - t0:.0f} s)", flush=True)
    errs = [e for e in p.errors if "prueba de error" not in e]
    chk(not errs, f"errores en la consola: {errs[:3]}")
    chk(not p.failed, f"peticiones fallidas: {p.failed[:3]}")
finally:
    p.close()
print(f"{ok} bien, {bad} mal ({time.time() - t00:.0f} s)")
sys.exit(1 if bad else 0)
