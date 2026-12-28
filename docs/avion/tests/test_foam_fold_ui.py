"""«Armar paso a paso» de punta a punta con aviones variados: servidor y página juntos, en Chrome sin ventana y con ratón de verdad.
Uso:  python3 test_foam_fold_ui.py [URL] [--gpu] [--shots CARPETA] [--parte i/n] [avión[/min|def|max] | tpl:plantilla …]
      python3 test_foam_fold_ui.py [URL] --gpu --partes [avión …]    → «Por partes»: cada parte y cada pasito
      python3 test_foam_fold_ui.py [URL] --gpu --hoja docs/avion/foam-doblado.png        → sólo la hoja de muestra (6 fotos)
Sin aviones usa los 18 de LISTA. No arranca ningún servidor (por defecto, http://127.0.0.1:8053/avion).
--gpu usa la tarjeta gráfica (sin ventana): así se puede medir la fluidez; sin ella Chrome dibuja por programa y los tiempos no valen.
Lo complementa test_fold_ui.py (tamaños de pantalla, dedo, lo que se recuerda y errores del servidor)."""
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ui_cdp  # noqa: E402

LISTA = ["trainer/def", "biplane/max", "canard/def", "floatplane/def", "twin_boom/def", "triplane/min", "jet_edf/max", "airliner/def", "sailplane_v/max", "aero3d/min",
         "warbird_gull/def", "seaplane/def", "tandem/def", "profile3d/def", "fw_zagi/def", "tpl:trainer", "tpl:glider", "tpl:fw_090"]
args = sys.argv[1:]


def opt(k, d=None):
    if k not in args:
        return d
    i = args.index(k)
    v = args[i + 1]
    del args[i:i + 2]
    return v


SH, HOJA, PARTE = opt("--shots"), opt("--hoja"), opt("--parte")
GPU, PARTES = "--gpu" in args, "--partes" in args
args = [a for a in args if a not in ("--gpu", "--partes")]
URL = next((a for a in args if a.startswith("http")), "http://127.0.0.1:8053/avion")
URL += "" if "lang=" in URL else ("&" if "?" in URL else "?") + "lang=es"      # (la página habla inglés si no se le dice nada)
WHAT = [a for a in args if not a.startswith("http")] or LISTA
if PARTE:
    i_, n_ = map(int, PARTE.split("/"))
    WHAT = WHAT[i_ - 1::n_]
if SH:
    os.makedirs(SH, exist_ok=True)
F = "window.plane.fold."
ok = bad = 0
TIMES = []


class Page(ui_cdp.Page):
    """La misma página de prueba, si se pide con la tarjeta gráfica de verdad."""
    def __init__(self, *a, **k):
        real = subprocess.Popen

        def start(cmd, *x, **y):
            if GPU:
                cmd = [c for c in cmd if c not in ("--use-angle=swiftshader", "--enable-unsafe-swiftshader")]
                cmd[4:4] = ["--enable-gpu", "--use-angle=gl-egl", "--ignore-gpu-blocklist"]
            return real(cmd, *x, **y)
        ui_cdp.subprocess.Popen = start
        try:
            super().__init__(*a, **k)
        finally:
            ui_cdp.subprocess.Popen = real


def chk(c, msg):
    global ok, bad
    ok, bad = ok + bool(c), bad + (not c)
    if not c:
        print("  ✗", msg, flush=True)
    return c


def do(code):
    return p.js(f"return {F}{code}")


def st():
    return do("state()")


def still(t=60):
    time.sleep(0.1)
    return p.wait(f"!{F}state().moving", t)


def motion(on):
    p.ws.call("Emulation.setEmulatedMedia", features=[] if on else [{"name": "prefers-reduced-motion", "value": "reduce"}])


def shot(n):
    if SH:
        time.sleep(0.25)
        p.shot(os.path.join(SH, n + ".png"))


def load(name):
    if name.startswith("tpl:"):
        k = json.dumps(name[4:])
        p.js(f"const L = await (await fetch('/api/plane/templates')).json(), t = L.find((x) => x.id === {k}); if (t) window.plane.load(t.design); else window.plane.template({k}); window.plane.method('foamboard'); return 1")
    else:
        t, _, s = name.partition("/")
        d = json.load(open(os.path.join(HERE, "designs", t + ".json")))["designs"][s or "def"]
        p.js(f"window.plane.load({json.dumps(d)}); window.plane.method('foamboard'); return 1")
    p.settle(400)
    p.js("document.querySelectorAll('.toast button').forEach((b) => b.click()); return 1")
    time.sleep(0.2)


def abre():
    p.click("#fold-open")
    p.wait(f"!{F}state().loading", 90)
    still()
    return st()


def cam():
    return p.js("const v = window.plane._view; return [...v.camera.position.toArray(), ...v.orbit.target.toArray()]")


def fuera():
    """cuántos píxeles se salen las piezas del hueco que dejan los paneles (0 = todo a la vista)"""
    b = do("bounds()")
    (x0, y0, x1, y1), (a0, c0, a1, c1) = b["pieces"], b["free"]
    return max(a0 - x0, c0 - y0, x1 - a1, y1 - c1, 0.0)


def fotogramas(code, t=60):
    """tiempos entre fotogramas (ms) mientras corre la animación que arranca `code`"""
    return p.js(f"""const T = []; let on = true, last = 0; const f = (t) => {{ if (last) T.push(t - last); last = t; if (on) requestAnimationFrame(f); }}; requestAnimationFrame(f);
        {code}; const t0 = performance.now(); await new Promise((r) => {{ const k = setInterval(() => {{ if ((!{F}state().playing && !{F}state().moving) || performance.now() - t0 > {t * 1000}) {{ clearInterval(k); r(); }} }}, 60); }}); on = false; return T""")


def letras():
    """letras que se ven: [texto, alto de letra, x0, y0, x1, y1, tenue]"""
    return p.js("return [...document.querySelectorAll('#labels .fl-j')].filter((e) => e.style.display !== 'none').map((e) => { const b = e.querySelector('b'), r = b.getBoundingClientRect(); return [b.textContent, parseFloat(getComputedStyle(b).fontSize), r.left, r.top, r.right, r.bottom, e.classList.contains('hid')]; })")


def full(name):
    tag = name.replace(":", "_").replace("/", "_")
    load(name)
    motion(False)
    before = cam()
    for _ in range(40):                                      # (la cámara vuela sola al cargar un avión: se espera a que pare)
        time.sleep(0.25)
        last, before = before, cam()
        if max(abs(a - b) for a, b in zip(last, before)) < 1e-3:
            break
    t0 = time.time()
    s = abre()
    if not chk(s["open"] and not s["error"] and s["copies"] > 0, f"{name}: no se abre ({s['error']})"):
        do("close()")
        return
    D = do("data()")
    par = {c["id"]: (q, c) for q in D["parts"] for c in q["copies"]}
    print(f"{name}: {s['copies']} copias, {s['joints']} uniones, {s['steps']} pasos; abre en {time.time() - t0:.1f} s", flush=True)
    T = do("test()")
    chk(T["ok"], f"{name}: datos {T['bad'][:3]}")
    do("speed(4)")
    # ---- las cuatro paradas, con sus botones
    for k, q in enumerate(("Plancha", "Separar", "Doblar", "Pegar")):
        p.click(f'.fd-stops [data-n="{k}"]')
        still()
        v = st()
        chk(v["stage"] == k and v["visible"] == s["copies"] - (s["tools"] if k == 3 else 0), f"{name}: parada {q}: {v['visible']} piezas a la vista")
        o = fuera()
        chk(o < 4, f"{name}: en «{q}» las piezas se salen {o:.0f} px o las tapan los paneles")
        shot(f"{tag}_{k}")
    fin = {i: do(f"pose({json.dumps(i)})") for i in par if par[i][0]["group"] != "template"}
    chk(max(abs(a - b) for i, q in fin.items() for a, b in zip(q["M"], par[i][1]["M"])) < 1e-6, f"{name}: montado no coincide con el servidor")
    for v in (2.15, 2.3, 2.45, 2.6, 2.75, 2.9):
        do(f"stage({v})")
        still()
        o = fuera()
        chk(o < 60, f"{name}: a media subida ({v}) se salen {o:.0f} px")
    # ---- en marcha
    motion(True)
    do("stage(0)")
    do("speed(1)")
    p.click('#fd-bottom [data-f="play"]')
    chk(p.wait(f"{F}state().stage === 1 && !{F}state().playing", 30), f"{name}: ▶ tiene que parar en «Separar» ({st()['stage']})")
    if GPU:
        do("stage(0)")
        T = fotogramas("document.querySelector('[data-f=\"build-all\"]').click()")
        chk(st()["stage"] == 3, f"{name}: «Armar todo» no llega al final ({st()['stage']})")
        T = sorted(T[3:])
        m, q95 = sum(T) / len(T), T[int(len(T) * 0.95)]
        TIMES.append((name, s["copies"], len(T), m, q95, T[-1]))
        print(f"  en marcha: {len(T)} fotogramas, media {m:.1f} ms, 95 % por debajo de {q95:.1f} ms, peor {T[-1]:.0f} ms", flush=True)
        busy = os.getloadavg()[0] > 1.5 * os.cpu_count()     # (Chrome va con prioridad mínima: con la máquina llena espera su turno y el tiempo no dice nada)
        chk(m < 25 or busy, f"{name}: a tirones ({m:.0f} ms por fotograma)")
        if m >= 25 and busy:
            print(f"  (máquina saturada, carga {os.getloadavg()[0]:.0f}: la fluidez no se juzga)")
    motion(False)
    js = p.js(f"{F}stage(1.5); let t = 0; for (let i = 0; i < 30; i++) {{ {F}stage(1 + i / 30); t += {F}frame(); }} return t / 30")
    chk(js < 12, f"{name}: {js:.1f} ms de cálculo por fotograma")
    # ---- paso a paso, hasta el final
    p.click('.fd-seg [data-f="step"]')
    still()
    seen = set()
    for n in range(1, s["steps"] + 1):
        v, d = st(), D["steps"][n - 1]
        chk(v["step"] == n and v["mode"] == "step", f"{name}: paso {n}")
        tx = p.js("return document.querySelector('#fd-bottom').innerText")
        chk(d["title"] in tx and not any(w in tx for w in ("undefined", "NaN", "null", "[object")), f"{name} paso {n}: texto {tx[:80]!r}")
        seen |= set(d["copies"])
        lost = [c for c in d["copies"] if not do(f"pose({json.dumps(c)})")]
        chk(not lost, f"{name} paso {n}: no se ven {lost[:3]}")
        o = fuera()
        chk(o < 6, f"{name} paso {n} «{d['title']}»: lo nuevo se sale {o:.0f} px")
        L = {j["letter"] for j in D["joints"] if j["step"] == n}
        chk(L <= {x["letter"] for x in do("letters()")}, f"{name} paso {n}: faltan letras {L}")
        # a medio paso: las piezas nuevas llegan por su lado, sin aparecer ya puestas
        p.js("const u = document.querySelector('#fd-u'); u.value = 0.3; u.dispatchEvent(new Event('input', { bubbles: true })); return 1")
        o = fuera()
        chk(o < 30, f"{name} paso {n} «{d['title']}»: al llegar se sale {o:.0f} px")
        for m in d.get("moves", []):
            q = do(f"pose({json.dumps(m['copies'][0])})")
            chk(q and max(abs(a - b) for a, b in zip(q["M"], par[m["copies"][0]][1]["M"])) > 20, f"{name} paso {n}: el conjunto {m['copies'][0]} no llega: ya estaba puesto")
        if n < s["steps"]:
            p.click('[data-f="next"]')
    chk(p.js("return document.querySelector('[data-f=\"next\"]').disabled"), f"{name}: «Siguiente» sigue activo en el último paso")
    do(f"step({s['steps']})")
    still()
    chk(seen == set(par) and st()["visible"] == s["copies"] - s["tools"], f"{name}: al último paso faltan piezas ({st()['visible']} de {s['copies'] - s['tools']})")
    shot(f"{tag}_ultimo")
    # ---- letras y pegamento
    p.click('.fd-seg [data-f="master"]')
    do("stage(3)")
    still()
    do("showLetters(false)")
    chk(not letras(), f"{name}: con las letras apagadas salen letras")
    p.click("#fd-letters")
    still()
    time.sleep(0.5)
    L = letras()
    chk(bool(L) == bool(s["joints"]) and all(x[1] >= 11 for x in L), f"{name}: letras pequeñas")
    over = [(a[0], b[0]) for i, a in enumerate(L) for b in L[i + 1:] if a[2] < b[4] - 1 and b[2] < a[4] - 1 and a[3] < b[5] - 1 and b[3] < a[5] - 1]
    chk(not over, f"{name}: letras amontonadas {over[:4]}")
    p.click("#fd-glue")
    chk(not letras() and not st()["glue"], f"{name}: apagar el pegamento")
    p.click("#fd-glue")
    if name == WHAT[0]:
        shot(f"{tag}_letras")
    do("showLetters(false)")
    # ---- separar
    r = p.rect("#fd-sep")
    p.drag(r[4] + 12, r[1], r[4] + r[2] - 3, r[1], 6)
    still()
    v = st()["separate"]
    e = max((abs(do(f"pose({json.dumps(i)})")["M"][k] - par[i][1]["M"][k] - v * par[i][1]["explode"][j]) for i in list(fin)[::5] for j, k in enumerate((3, 7, 11))), default=0)
    z = p.js(f"return [...{F}data().parts.flatMap((q) => q.copies.map((c) => {F}pose(c.id)).filter(Boolean).map((P) => Math.min(...q.facets.flatMap((f, i) => {{ const m = P.facets[i]; return f.outline.flatMap(([u, v]) => f.w.map((w) => P.M[8] * (m[0] * u + m[1] * v + m[2] * w + m[3]) + P.M[9] * (m[4] * u + m[5] * v + m[6] * w + m[7]) + P.M[10] * (m[8] * u + m[9] * v + m[10] * w + m[11]) + P.M[11])); }}))))].reduce((a, b) => Math.min(a, b)) - window.plane._view.shadowPlane.position.z")
    chk(z > -0.5, f"{name}: al separar, una pieza queda {-z:.0f} mm bajo el suelo")
    chk(v > 0.9 and e < 0.5, f"{name}: separar {v} (error {e:.2f} mm)")
    p.click('.fd-top [data-f="fit"]')
    still()
    chk(fuera() < 4, f"{name}: separado no cabe ({fuera():.0f} px)")
    time.sleep(0.3)
    shot(f"{tag}_separado")
    do("separate(0)")
    still()
    # ---- una pieza sola, pliegue a pliegue (la de más pliegues y una caja o larguero)
    B = sorted((q for q in D["parts"] if q["hinges"]), key=lambda q: -len(q["hinges"]))
    for q in [B[0]] + [q for q in B[1:] if any(abs(h["angle"]) > 60 and h["kind"] == "score" for h in q["hinges"])][:1] if B else []:
        c = q["copies"][0]["id"]
        do(f"solo({json.dumps(c)})")
        still()
        G = len({h["order"] for h in q["hinges"] if h["kind"] != "hinge"})
        n = 0
        while G and st()["soloFold"] < 0.999 and n < 30:
            p.click('#fd-side [data-f="one"]')
            still()
            n += 1
            chk(abs(st()["soloFold"] - n / G) < 1e-3, f"{name} {c}: pliegue {n} de {G} ({st()['soloFold']:.2f})")
        chk(fuera() < 4, f"{name} {c}: sola no cabe ({fuera():.0f} px)")
        if G:
            now = do(f"pose({json.dumps(c)})")["facets"]
            e = max(abs(a - b) for x, y in zip(now, fin[c]["facets"]) for a, b in zip(x, y)) if c in fin else 0
            chk(e < 1e-6, f"{name} {c}: doblada a mano no queda como en el avión ({e:.3f})")
        shot(f"{tag}_sola_{q['id']}")
        p.click('#fd-side .fd-h [data-f="back"]')
        chk(st()["solo"] is None, f"{name}: «Volver al avión»")
        still()
    # ---- menú del botón derecho
    do("glue(false)")
    big = [c["id"] for q in B for c in q["copies"]] + list(fin)
    xy = c = None
    for c in big:
        if c in fin and par[c][0]["hinges"]:
            xy = do(f"screen({json.dumps(c)})")
            if xy:
                break
    if chk(bool(xy), f"{name}: no hay ninguna pieza que tocar"):
        def menu(f):
            q = do(f"screen({json.dumps(c)})") or xy
            p.click_xy(*q, button="right")
            chk(p.js("return document.querySelectorAll('#fd-menu:not([hidden]) button').length") in (8, 9), f"{name}: menú")
            if f == "pull":
                shot(f"{tag}_menu")
            p.click(f'#fd-menu [data-f="{f}"]')
            still()
        menu("pull")
        chk(max(abs(a - b) for a, b in zip(do(f"pose({json.dumps(c)})")["M"], fin[c]["M"])) > 5, f"{name}: menú → Separar no mueve {c}")
        p.click('[data-f="pull"]')
        still()
        menu("mates")
        chk(p.js("return document.querySelectorAll('.fd-mates[open] .fd-m').length") >= 1, f"{name}: menú → ¿Con qué se pega?")
        menu("hide")
        chk(c in st()["hidden"], f"{name}: menú → Ocultar")
        p.click('#fd-bottom [data-f="showall"]')
        chk(not st()["hidden"], f"{name}: mostrar todas")
        menu("solo")
        chk(st()["solo"] == c, f"{name}: menú → Ver sola")
        p.key("Escape")
        chk(st()["solo"] is None and st()["open"], f"{name}: Esc vuelve al avión")
    do("glue(true)")
    # ---- pieza por pieza: sólo se mueve la elegida
    if xy:
        do(f"piece({json.dumps(c)}, 0)")
        still()
        for v in range(4):
            p.click(f'.fd-stops [data-n="{v}"]')
            still()
            q = st()
            chk(q["mode"] == "piece" and q["piece"] == c and q["v"] == v, f"{name}: pieza por pieza, parada {v} ({q['v']})")
            o = fuera()
            chk(o < 6, f"{name}: pieza por pieza, en la parada {v} se sale {o:.0f} px")
        e = max(abs(a - b) for x, y in zip(do(f"pose({json.dumps(c)})")["facets"], fin[c]["facets"]) for a, b in zip(x, y))
        chk(e < 1e-6, f"{name}: pieza por pieza no acaba doblada como en el avión")
        if name == WHAT[0]:
            do(f"piece({json.dumps(c)}, 1.6)")
            still()
            shot(f"{tag}_pieza")
        p.click('#fd-bottom [data-f="next"]')
        still()
        chk(st()["piece"] != c, f"{name}: «siguiente» no cambia de pieza")
        p.click('.fd-seg [data-f="master"]')
        still()
        chk(st()["mode"] == "master" and st()["visible"] == s["copies"] - s["tools"], f"{name}: volver a todo el avión")
    # ---- salir, y cambiar entre imprimir y foamboard con el taller abierto
    for _ in range(4):
        if st()["open"]:
            p.key("Escape")
    chk(not st()["open"], f"{name}: Esc no sale")
    time.sleep(0.3)
    chk(max(abs(a - b) for a, b in zip(before, cam())) < 0.1, f"{name}: la cámara no vuelve a su sitio")
    geo0 = p.js("return window.plane._view.renderer.info.memory.geometries")
    abre()
    p.js("window.plane.method('print'); return 1")
    p.settle(500)
    chk(not st()["open"] and p.js("return !document.body.classList.contains('fold-on') && getComputedStyle(document.querySelector('#fold-open')).display === 'none'"), f"{name}: al pasar a impresión el taller sigue abierto")
    p.js("window.plane.method('foamboard'); return 1")
    p.settle(500)
    s2 = abre()
    chk(s2["open"] and s2["copies"] == s["copies"], f"{name}: al volver a foamboard no se abre igual")
    do("close()")
    p.settle(300)
    geo = p.js("return window.plane._view.renderer.info.memory.geometries")
    chk(geo - geo0 < 12, f"{name}: quedan geometrías sin borrar ({geo0} → {geo})")


def partes(name):
    """«Por partes», pasito a pasito: lo nuevo se ve (y no tapado por otra pieza), llega dentro del cuadro, la vista no se mueve sin motivo, y al
    acabar están todas las piezas. (Que nada flote ni atraviese lo ya puesto lo mira test_foldblocks.mjs con los mismos datos.)"""
    load(name)
    motion(False)
    s = abre()
    if not chk(s["open"] and not s["error"] and s["copies"] > 0, f"{name}: no se abre ({s['error']})"):
        do("close()")
        return
    L, n, vuelcos = do("parts()"), 0, 0
    chk(L and L[-1]["level"] == 3 and all(b["steps"] > 0 for b in L), f"{name}: partes {[b['name'] for b in L]}")
    for b in L:
        q = do(f"block({json.dumps(b['id'])})")
        still()
        D = do("data()")
        plantilla = {c["id"] for x in D["parts"] if x["group"] == "template" for c in x["copies"]}
        chk(q["steps"] == b["steps"] and q["copies"] == len(b["all"]), f"{name} · {b['name']}: {q['steps']} pasitos y {q['copies']} piezas")
        prev, high = None, None
        for k, d in enumerate(D["steps"], 1):
            do(f"step({k})")
            still()
            t, n = f"{name} · {b['name']} {k} «{d['title']}»", n + 1
            v, c = do("sight()"), cam()
            vista = st()["view"]
            alto = p.js("const r = document.querySelector('.fd-nav.primary').getBoundingClientRect(); return innerWidth - r.right")
            if prev and prev[0] == vista:
                m = max(abs(x - y) for x, y in zip(prev[1], c))
                chk(m < 0.5, f"{t}: la vista se mueve {m:.0f} mm sin motivo")
            elif prev and prev[0].endswith("|u") != vista.endswith("|u"):
                vuelcos += 1
            prev = (vista, c)
            chk(high is None or abs(high - alto) < 40, f"{t}: «Siguiente» cambia de sitio")
            high = alto
            chk(not v or v["now"] >= 0.4, f"{t}: lo nuevo no se ve ({100 * (v or {}).get('now', 0):.0f} %)")
            faltan = [x for x in d["copies"] + [y for m in d.get("moves", []) for y in m["copies"]] + d.get("bench", []) if x not in plantilla and not do(f"pose({json.dumps(x)})")]
            chk(not faltan, f"{t}: no están {faltan[:3]}")
            tx = p.js("return document.querySelector('#fd-bottom').textContent")
            chk(d["title"] in tx and not any(w in tx for w in ("undefined", "NaN", "null", "[object", "en cada mitad")), f"{t}: texto {tx[:90]!r}")
            chk(p.js("return document.querySelector('.fd-tx').scrollHeight <= document.querySelector('.fd-tx').clientHeight + 2"), f"{t}: el texto no cabe")
            shot(f"{name.replace('/', '_').replace(':', '_')}_{b['id'].replace('|', '-').replace(' ', '_')}_{k:02d}")
            for u in (0.02, 0.3, 0.7):
                p.js(f"const u = document.querySelector('#fd-u'); u.value = {u}; u.dispatchEvent(new Event('input', {{ bubbles: true }})); return 1")
                still()
                o = fuera()
                chk(o < 14, f"{t}: al {100 * u:.0f} % se sale {o:.0f} px")
        do(f"step({b['steps']})")
        still()
        ult = D["steps"][-1].get("focus")
        want = {x for x in b["all"] if x not in plantilla and (not ult or x in ult)}
        lost = [x for x in want if not do(f"pose({json.dumps(x)})")]
        chk(not lost, f"{name} · {b['name']}: al terminar faltan {lost[:4]}")
    do("block(null)")
    still()
    chk(st()["block"] is None and st()["stage"] == 3, f"{name}: vuelve el avión montado")
    do("close()")
    print(f"{name}: {len(L)} partes, {n} pasitos, {vuelcos} veces se mira desde abajo", flush=True)


def hoja():
    """docs/avion/foam-doblado.png: plancha, separado, doblando, pegado, uniones y una pieza."""
    from PIL import Image, ImageDraw, ImageFont
    motion(False)
    load("biplane/def")
    abre()
    big = "wing2_1_R"
    big = big if do(f"pose({json.dumps(big)})") is not None else do("data()")["parts"][0]["copies"][0]["id"]
    S = [("1 · Plancha: las piezas dibujadas", "glue(false)", "stage(0)"), ("2 · Recortar: cortadas y repartidas", "stage(1)"), ("3 · Doblar: cada una por sus líneas", "stage(2)"),
         ("4 · Pegar: el avión montado", "stage(3)"), ("5 · Uniones: la misma letra se pega con la misma letra", "glue(true)", "showLetters(true)", "separate(1)"), ("6 · Una pieza sola, pliegue a pliegue", "separate(0)", f"solo({json.dumps(big)})", f"foldPart({json.dumps(big)}, 0.22)")]
    im, tmp = [], os.path.join(os.path.dirname(os.path.abspath(HOJA)), ".hoja_tmp.png")
    ft = next((f for f in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",) if os.path.exists(f)), None)
    for t, *q in S:
        for c in q:
            do(c)
            still()
        time.sleep(0.6)
        p.shot(tmp)
        a = Image.open(tmp).convert("RGB")
        b = Image.new("RGB", (a.width, a.height + 46), "#0b131e")
        b.paste(a, (0, 46))
        ImageDraw.Draw(b).text((16, 9), t, fill="#ffd094", font=ImageFont.truetype(ft, 24) if ft else None)
        im.append(b)
    os.remove(tmp)
    W, H = im[0].size
    o = Image.new("RGB", (W * 2 + 8, H * 3 + 16), "#33475f")
    for i, a in enumerate(im):
        o.paste(a, ((i % 2) * (W + 8), (i // 2) * (H + 8)))
    o.save(HOJA)
    do("close()")
    print("hoja", HOJA, o.size)


p = Page(URL, 1280, 800, cport=9500 + os.getpid() % 60)
try:
    if not chk(p.js("return !!(window.plane && window.plane.fold)"), f"la página no arranca: {p.errors[:2]}"):
        sys.exit(1)
    p.key("Escape")
    if GPU:
        print("dibuja:", p.js("const g = window.plane._view.renderer.getContext(), e = g.getExtension('WEBGL_debug_renderer_info'); return e ? g.getParameter(e.UNMASKED_RENDERER_WEBGL) : '?'"))
    if HOJA:
        hoja()
    else:
        for w in WHAT:
            try:
                (partes if PARTES else full)(w)
            except Exception as e:
                chk(False, f"{w}: {type(e).__name__}: {str(e)[:300]}")
                p.goto(URL)
                p.key("Escape")
    chk(not p.errors, f"errores en la consola: {p.errors[:4]}")
    chk(not p.failed, f"peticiones fallidas: {p.failed[:4]}")
finally:
    p.close()
if TIMES:
    print(f"fluidez: peor media {max(t[3] for t in TIMES):.1f} ms, peor 95 % {max(t[4] for t in TIMES):.1f} ms, peor fotograma {max(t[5] for t in TIMES):.0f} ms en {len(TIMES)} aviones")
print(f"{ok} bien, {bad} mal")
sys.exit(1 if bad else 0)
