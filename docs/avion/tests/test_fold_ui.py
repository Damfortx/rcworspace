"""Prueba de «Armar paso a paso» (foldlab.js) con Chrome sin ventana y ratón/dedo/teclado de verdad.
Uso: python3 test_fold_ui.py [URL] [--vida | --corto | --ronda2] [--shots CARPETA] [--muestra mini_ala] [diseño…]      (por defecto http://127.0.0.1:8052/avion y trainer)
Con --muestra usa docs/avion/tests/fold/<muestra>.json en vez de la ruta del servidor. No arranca ningún servidor."""
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from ui_cdp import Page  # noqa: E402
import ui_cdp  # noqa: E402

args = sys.argv[1:]


def opt(k, d=None):
    if k in args:
        i = args.index(k)
        v = args[i + 1]
        del args[i:i + 2]
        return v
    return d


SH, FIX, PASOS = opt("--shots"), opt("--muestra"), opt("--pasos", "")   # --pasos 1,4 o todos: fotos de esos pasos
GPU = "--gpu" in args                                                     # con la tarjeta gráfica (mucho más rápido)
args = [a for a in args if a != "--gpu"]
SOLO = "--corto" in args                                                  # sin las pruebas de tamaños, dedo y plano
args = [a for a in args if a != "--corto"]
URL = next((a for a in args if a.startswith("http")), "http://127.0.0.1:8052/avion")
URL += "" if "lang=" in URL else ("&" if "?" in URL else "?") + "lang=es"      # (la página habla inglés si no se le dice nada)
RONDA2 = "--ronda2" in args                                               # sólo los hallazgos de la ronda 2 (foam_fold_ronda2.md)
args = [a for a in args if a != "--ronda2"]
VIDA = "--vida" in args                                                   # sólo lo de recordar, cambiar y errores
args = [a for a in args if a != "--vida"]
WHAT = [a for a in args if not a.startswith("http")] or ["trainer"]
if SH:
    os.makedirs(SH, exist_ok=True)
ok = bad = 0
F = "window.plane.fold."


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
    return p.js(f"return {F}{code}")


def shot(n):
    if SH:
        time.sleep(0.3)
        p.shot(os.path.join(SH, n + ".png"))


def still(t=60):
    time.sleep(0.15)
    return p.wait(f"!{F}state().moving", t)


def motion(on):
    """sin animaciones casi todo (Chrome sin tarjeta gráfica tarda mucho por fotograma); con ellas, sólo lo que las prueba"""
    p.ws.call("Emulation.setEmulatedMedia", features=[] if on else [{"name": "prefers-reduced-motion", "value": "reduce"}])


def cam():
    return p.js("const v = window.plane._view; return [...v.camera.position.toArray(), ...v.orbit.target.toArray()].map(x => +x.toFixed(2))")


def load(name):
    if name.startswith("tpl:"):
        p.js(f"const L = await (await fetch('/api/plane/templates')).json(), t = L.find((x) => x.id === {json.dumps(name[4:])}); if (t) window.plane.load(t.design); else window.plane.template({json.dumps(name[4:])}); window.plane.method('foamboard'); return 1")
    else:
        name, _, size = name.partition("/")
        d = json.load(open(os.path.join(HERE, "designs", name + ".json")))["designs"][size or "def"]
        p.js(f"window.plane.load({json.dumps(d)}); window.plane.method('foamboard'); return 1")
    p.settle(400)
    p.js("await window.plane.foamPlans(); document.querySelectorAll('.toast button').forEach((b) => b.click()); return 1")
    time.sleep(0.4)


def open_():
    """con el botón grande; con --muestra, los datos se dan a mano"""
    if FIX:
        fx = json.load(open(os.path.join(HERE, "fold", FIX + ".json")))
        p.js(f"await {F}open({json.dumps(fx)}); return 1")
    else:
        t0 = time.time()
        p.click("#fold-open")
        p.wait(f"!{F}state().loading", 60)
        print(f"  el servidor tardó {time.time() - t0:.1f} s", flush=True)
    still()
    return st()


def full(name):
    load(name)
    tag = name.replace(":", "_").replace("/", "_")
    before, vis = cam(), p.js("return [...document.querySelector('#view').children].filter(e => getComputedStyle(e).display !== 'none').map(e => e.id || e.className).join()")
    s = open_()
    chk(s["open"] and not s["error"] and s["copies"] > 0, f"{name}: se abre ({s['error']})")
    if not s["copies"]:
        do("close()")
        return
    T = do("test()")
    chk(T["ok"], f"{name}: datos correctos {T['bad'][:4]} (+{max(0, len(T['bad']) - 4)})")
    print(f"  {name}: {s['parts']} piezas, {s['copies']} copias, {s['joints']} uniones, {s['steps']} pasos, montar escena {s['buildMs']} ms")
    # barra maestra
    for v in (0, 0.5, 1, 1.5, 2, 2.5, 3):
        q = do(f"stage({v})")
        chk(q["stage"] == v and q["visible"] == s["copies"] - (s["tools"] if v > 2.9 else 0), f"{name}: parada {v}")
        still()
        shot(f"{tag}_m{v}")
    ids = [c["id"] for q in p.js(f"return {F}data().parts") for c in q["copies"]]
    d = p.js(f"const D = {F}data(); let m = 0; for (const q of D.parts) for (const c of q.copies) {{ const P = {F}pose(c.id); if (P) c.M.forEach((v, i) => m = Math.max(m, Math.abs(v - P.M[i]))); }} return m")
    chk(d < 1e-6, f"{name}: pegado = matriz del servidor ({d})")
    # cálculo por fotograma, sin contar la tarjeta gráfica
    do("stage(1.5)")
    ms = p.js(f"let t = 0; for (let i = 0; i < 40; i++) {{ {F}stage(1 + i / 40); t += {F}frame(); }} return t / 40")
    chk(ms < 12, f"{name}: cálculo por fotograma {ms:.1f} ms")
    print(f"  {name}: {ms:.2f} ms de cálculo por fotograma")
    # deslizador con el ratón
    do("stage(0)")
    r = p.rect("#fd-stage")
    p.drag(r[4] + 12, r[1], r[4] + r[2] * 0.66, r[1], 12)
    chk(1.7 < st()["stage"] < 2.2, f"{name}: arrastrar la barra ({st()['stage']})")
    motion(True)
    do("stage(2.8)")
    p.click('[data-f="build-all"]')
    chk(st()["stage"] < 3, f"{name}: «Armar todo» se mueve poco a poco")
    chk(p.wait(f"{F}state().stage === 3 && !{F}state().moving", 90), f"{name}: «Armar todo»")
    motion(False)
    # paso a paso
    p.click('[data-f="step"]')
    q = st()
    chk(q["mode"] == "step" and q["step"] == 1, f"{name}: modo paso a paso")
    p.click('[data-f="next"]')
    chk(st()["step"] == min(2, q["steps"]), f"{name}: siguiente")
    p.key("ArrowRight")
    chk(st()["step"] == min(3, q["steps"]), f"{name}: flecha derecha")
    if SH:
        for n in [k for k in range(1, q["steps"] + 1) if PASOS == "todos" or str(k) in PASOS.split(",")]:
            p.js(f"{F}step({n}); document.querySelector('#fd-u').value = 0.5; document.querySelector('#fd-u').dispatchEvent(new Event('input', {{bubbles: true}})); return 1")
            still()
            shot(f"{tag}_p{n:02d}a")
            do(f"step({n})")
            still()
            shot(f"{tag}_p{n:02d}b")
    do("step(2)")
    if 2 in st()["done"]:
        p.click("#fd-done")
    p.click("#fd-done")
    chk(2 in st()["done"], f"{name}: «Hecho» se marca")
    # tocar piezas, uniones y menú
    do("stage(3)")
    still()
    xy = None
    for c in ids:
        xy = do(f"screen({json.dumps(c)})")
        if xy:
            break
    chk(bool(xy), f"{name}: hay una pieza a la vista")
    if xy:
        do("glue(false)")
        p.click_xy(*xy)
        time.sleep(0.2)
        chk(st()["picked"] == c, f"{name}: tocar la pieza {c} ({st()['picked']})")
        p.click_xy(*xy, button="right")
        chk(p.js("return !document.querySelector('#fd-menu').hidden && document.querySelectorAll('#fd-menu button').length") in (8, 9), f"{name}: menú con 8 cosas, o 9 si la pieza va dentro de una parte")
        shot(f"{tag}_menu")
        p.click('#fd-menu [data-f="hide"]')
        chk(c in st()["hidden"] and st()["visible"] == s["copies"] - s["tools"] - 1, f"{name}: ocultar")
        p.click('[data-f="showall"]')
        chk(not st()["hidden"], f"{name}: mostrar todas")
        do("glue(true)")
        chk(not p.js(f"return {F}letters()"), f"{name}: en el avión entero las letras empiezan ocultas")
        do("showLetters(true)")
    if s["joints"]:
        j = p.js(f"return {F}letters()")
        chk(len({x["id"] for x in j}) == s["joints"] and all(sum(y["id"] == x["id"] for y in j) == 2 for x in j[:40]), f"{name}: letras en las dos piezas de cada unión")
        do(f"joint({json.dumps(j[len(j) // 2]['id'])})")
        still()
        chk("mm" in p.js("return document.querySelector('.fd-jt').innerText") and st()["labels"] == 2, f"{name}: ficha de la unión")
        shot(f"{tag}_union")
        do("joint(null)")
    # separar
    do("stage(3)")
    p.click('[data-f="fit"]')
    # por partes: cada parte se abre, trae sus piezas, y al acabar se marca
    L = p.js(f"return {F}parts()")
    if L:
        chk(all(b["steps"] > 0 for b in L) and L[-1]["level"] == 3, f"{name}: partes ({[b['name'] for b in L]})")
        b = L[0]
        p.click("#fd-blocks")
        chk(p.js("return document.querySelectorAll('.fd-card').length") == len(L), f"{name}: una tarjeta por parte")
        p.js(f"document.querySelector('.fd-card').click(); return 1")
        still()
        q = st()
        chk(q["block"] == b["id"] and q["mode"] == "step" and q["steps"] == b["steps"] and q["copies"] == len(b["all"]), f"{name}: abre «{b['name']}»")
        do(f"step({b['steps']})")
        still()
        tools = p.js(f"return {F}data().parts.filter((q) => q.group === 'template').flatMap((q) => q.copies).length")
        chk(len(b["all"]) - tools <= st()["visible"] <= len(b["all"]), f"{name}: en el último pasito están todas sus piezas ({st()['visible']} de {len(b['all'])})")
        p.click('[data-f="finish"]')
        chk(p.js("return document.querySelectorAll('.fd-card.ok').length") == 1, f"{name}: parte lista")
        p.click('[data-f="whole"]')
        still()
        chk(st()["block"] is None and st()["copies"] == s["copies"], f"{name}: vuelve el avión entero")
    r = p.rect("#fd-sep")
    p.drag(r[4] + 12, r[1], r[4] + r[2] - 4, r[1])
    chk(st()["separate"] > 0.85, f"{name}: separar ({st()['separate']})")
    still()
    shot(f"{tag}_sep")
    do("separate(0)")
    # mesa de una pieza (la de más pliegues)
    big = p.js(f"const D = {F}data(); return D.parts.slice().sort((a, b) => b.hinges.length - a.hinges.length)[0].copies[0].id")
    do(f"solo({json.dumps(big)})")
    still()
    q = st()
    chk(q["solo"] == big and q["visible"] == 1 and q["soloFold"] == 0, f"{name}: ver sola {big}")
    shot(f"{tag}_solo0")
    if q["folds"]:
        p.click('[data-f="one"]')
        time.sleep(0.2)
        still()
        shot(f"{tag}_solo1")
        chk(0 < st()["soloFold"] <= 1, f"{name}: doblar uno ({st()['soloFold']})")
        r = p.rect("#fd-sf")
        p.drag(r[4] + r[2] * 0.3, r[1], r[4] + r[2] - 4, r[1])
        still()
        shot(f"{tag}_solo2")
        chk(st()["soloFold"] > 0.95, f"{name}: deslizador propio ({st()['soloFold']})")
    p.key("Escape")
    chk(st()["solo"] is None and st()["open"], f"{name}: Esc sale de la pieza")
    for _ in range(3):
        if st()["open"]:
            p.key("Escape")
    chk(not st()["open"], f"{name}: Esc sale del modo")
    time.sleep(0.4)
    after = cam()
    chk(max(abs(a - b) for a, b in zip(before, after)) < 0.1, f"{name}: la cámara vuelve")
    chk(vis == p.js("return [...document.querySelector('#view').children].filter(e => getComputedStyle(e).display !== 'none').map(e => e.id || e.className).join()"), f"{name}: la página queda como estaba")
    chk(p.js("return window.plane._view.G.alt.children.every(m => m.visible) && !window.plane._view.G.alt.children.some(m => m.name === 'fold-proxy')"), f"{name}: el avión montado vuelve")
    shot(f"{tag}_salir")


def sizes():                                                 # (con ratón: 36 px; con el dedo, 44, en las demás)
    for w, h in ((1024, 768), (777, 700), (777, 1000)):
        p.size(w, h)
        time.sleep(0.5)
        open_()
        do("stage(3)")
        for m in ("master", "step", "solo"):
            if m == "step":
                do("step(2)")
            if m == "solo":
                do("solo(%s)" % json.dumps(p.js(f"return {F}data().parts.slice().sort((a, b) => b.hinges.length - a.hinges.length)[0].copies[0].id")))
            still()
            out = p.js("return [...document.querySelectorAll('.fold button, .fold select')].filter(e => e.offsetParent && !e.closest('.fd-scroll, .fd-js')).map(e => [e.textContent.trim().slice(0, 14), e.getBoundingClientRect()]).filter(([t, b]) => b.left < -1 || b.right > innerWidth + 1 || b.bottom > innerHeight + 1 || b.height < 35.5).map(([t, b]) => t + ' ' + [b.left, b.right, b.bottom, b.height].map(Math.round))")
            chk(not out, f"{w}×{h} {m}: botones fuera o pequeños {out}")
            shot(f"t{w}x{h}_{m}")
        do("close()")
    p.size(1280, 800)


def touch():
    p.size(1024, 768, True)
    time.sleep(0.4)
    open_()
    do("stage(3)")
    still()
    do("glue(false)")
    ids = [c["id"] for q in p.js(f"return {F}data().parts") for c in q["copies"]]
    xy = next((v for v in (do(f"screen({json.dumps(i)})") for i in ids) if v), None)
    p.ws.call("Input.dispatchTouchEvent", type="touchStart", touchPoints=[{"x": xy[0], "y": xy[1]}])
    time.sleep(0.8)
    p.ws.call("Input.dispatchTouchEvent", type="touchEnd", touchPoints=[])
    chk(p.js("return !document.querySelector('#fd-menu').hidden"), "dedo quieto: sale el menú")
    p.key("Escape")
    r = p.rect("#fd-stage")
    do("stage(0)")
    p.touch_drag(r[4] + 12, r[1], r[4] + r[2] * 0.6, r[1])
    chk(1.2 < st()["stage"] < 2.4, f"arrastrar la barra con el dedo ({st()['stage']})")
    do("glue(true)")
    do("close()")
    p.size(1280, 800)


def calm():
    open_()
    p.click('[data-f="play"]')
    time.sleep(0.2)
    chk(st()["stage"] == 1 and not st()["moving"], f"menos movimiento: salta a la parada siguiente ({st()['stage']})")
    do("close()")


def vida():
    """lo que se recuerda, cambiar el avión con el taller abierto, ir al plano y los errores"""
    open_()
    do("step(3)")
    if 3 not in st()["done"]:
        p.click("#fd-done")
    do("close()")
    p.goto(URL)
    p.key("Escape")
    motion(False)
    p.js("window.plane.step(0); return 1")
    p.settle(400)
    open_()
    chk(3 in st()["done"], "«Hecho» se recuerda al recargar")
    do("stage(3)")
    if not FIX:
        a = p.js(f"return {F}data().hash")
        p.js("window.plane.set('wing.span', 960); return 1")
        chk(p.wait(f"{F}data() && {F}data().hash !== {json.dumps(a)} && !{F}state().loading", 60), "si cambia el avión, el taller se actualiza solo")
        chk(st()["stage"] == 3 and st()["copies"] > 0, "y sigue en la misma parada")
    c = p.js(f"return {F}data().parts[0]")
    do(f"solo({json.dumps(c['copies'][0]['id'])})")
    still()
    p.click('#fd-side [data-f="plan"]')
    time.sleep(0.6)
    q = p.js("return window.plane.plansView()")
    chk(not st()["open"] and q["open"] and q["selected"] == c["id"], f"«Ver en el plano» lleva a la pieza ({q['selected']})")
    p.js("window.plane.plansView({select: null, open: false}); window.plane.step(0); return 1")
    if FIX:
        return
    p.js("window._f = window.fetch; window.fetch = (u, o) => String(u).includes('/foam/fold') ? Promise.resolve(new Response('{\"detail\":\"prueba de error\"}', {status: 500})) : window._f(u, o); window.plane.set('wing.span', 970); return 1")
    p.settle(400)
    p.click("#fold-open")
    chk(p.wait("document.querySelector('.fd-load .err')", 20), "error del servidor: se ve un aviso")
    chk("prueba de error" in p.js("return document.querySelector('.fd-load').innerText"), "el aviso dice qué pasó")
    shot("error")
    p.js("window.fetch = window._f; return 1")
    p.click('.fd-load [data-f="retry"]')
    chk(p.wait(f"{F}state().copies > 0 && !{F}state().loading", 60), "«Reintentar» funciona")
    do("close()")


def plan():
    if FIX:
        return
    p.js("window.plane.plansView({open: true}); return 1")
    time.sleep(0.5)
    chk(p.js("return document.querySelectorAll('#pl-svg .pg').length") == 0, "la capa de pegamento empieza apagada")
    p.click("[data-glue]")
    chk(p.wait("document.querySelectorAll('#pl-svg .pg text').length > 0", 40), "la capa de pegamento se dibuja")
    n = p.js("return document.querySelectorAll('#pl-svg .pg text').length")
    chk(n == 2 * p.js(f"return {F}data().joints.length"), f"dos letras por unión en el plano ({n})")
    shot("plano_letras")
    p.click("[data-glue]")
    chk(p.js("return document.querySelectorAll('#pl-svg .pg').length") == 0, "y se quita")
    p.js("window.plane.plansView({open: false}); return 1")


def salto(code, t=1.2):
    """lo más que se mueve una cara entre dos fotogramas (mm) al pulsar algo, qué pieza es, cuántos fotogramas hubo y cuánto recorre en total"""
    return p.js(f"""const D = {F}data(), ids = D.parts.flatMap((q) => q.copies.map((c) => [c.id, q.facets[0].outline[0]])), at = () => {{ const o = new Map(); for (const [id, u] of ids) {{ const P = {F}pose(id); if (!P) continue; const m = P.M, f = P.facets[0], x = [f[0]*u[0]+f[1]*u[1]+f[3], f[4]*u[0]+f[5]*u[1]+f[7], f[8]*u[0]+f[9]*u[1]+f[11]]; o.set(id, [m[0]*x[0]+m[1]*x[1]+m[2]*x[2]+m[3], m[4]*x[0]+m[5]*x[1]+m[6]*x[2]+m[7], m[8]*x[0]+m[9]*x[1]+m[10]*x[2]+m[11]]); }} return o; }};
        const raf = () => new Promise((r) => requestAnimationFrame(r)); await raf(); await raf(); let a = at(), big = 0, who = '', n = 0; const a0 = a; {code}; const t0 = performance.now(); while (performance.now() - t0 < {t * 1000}) {{ await raf(); const b = at(); n++; for (const [k, v] of b) if (a.has(k)) {{ const w = a.get(k), d = Math.hypot(v[0]-w[0], v[1]-w[1], v[2]-w[2]); if (d > big) {{ big = d; who = k; }} }} a = b; }} let far = 0; if (who && a.has(who)) {{ const v = a.get(who), w = a0.get(who) || v; far = Math.hypot(v[0]-w[0], v[1]-w[1], v[2]-w[2]); }} return [big, who, n, far]""")


def ronda2():
    """los hallazgos U2 a U16 de foam_fold_ronda2.md que se ven en la página"""
    open_()
    # U2: la página llama a cada pieza como el plano, y dice dónde va
    nm = p.js(f"return {F}data().parts.flatMap((q) => q.copies.filter((c) => c.place).map((c) => [c.id, c.name, c.place]))")
    chk(nm, "U2: hay piezas con el nombre del otro lado")
    do("stage(3)")
    still()
    for i, n, pl in nm[:2]:
        do(f"solo({json.dumps(i)})")
        still()
        t = p.js("return document.querySelector('#fd-side').textContent")
        chk(n in t and pl in t, f"U2: la ficha de {i} dice «{n}» y «{pl}»")
        do("solo(null)")
    do("step(1)")
    t = p.js("return document.querySelector('#fd-bottom').textContent")
    chk(nm[0][1] in t and "lado" in t, "U2: el paso 1 avisa del lado")
    L = do("parts()")
    lados = [b for b in L if b["kind"] == "half"]
    par = {c["id"]: c for q in p.js(f"return {F}data().parts") for c in q["copies"]}
    chk(lados and all(par[c]["side"] in ("", "R" if "derecho" in b["name"] else "L") for b in lados for c in b["copies"]), "U2: «Por partes»: el lado del nombre es el del avión")
    # U4: lo apartado vuelve
    do("stage(3)")
    still()
    c = nm[0][0]
    home = do(f"pose({json.dumps(c)})")["M"]
    do(f"glue(false)")
    for _ in range(4):                                        # (con la máquina llena la cámara aún puede estar llegando)
        if st()["picked"] != c:
            time.sleep(0.4)
            still()
            p.click_xy(*(do(f"screen({json.dumps(c)})") or (640, 300)))
    chk(st()["picked"] == c, f"tocar {c}")
    p.click('#fd-side [data-f="pull"]')
    still()
    far = max(abs(a - b) for a, b in zip(home, do(f"pose({json.dumps(c)})")["M"]))
    chk(far > 5 and p.js("return !!document.querySelector('#fd-bottom [data-f=\"together\"]')"), f"U4: con algo apartado sale «Juntar lo apartado» ({far:.0f} mm)")
    p.click('#fd-bottom [data-f="unfold-all"]')
    still()
    p.click('#fd-bottom [data-f="build-all"]')
    still()
    chk(max(abs(a - b) for a, b in zip(home, do(f"pose({json.dumps(c)})")["M"])) < 1e-6, "U4: «Armar todo» deja cada pieza en su sitio")
    # U10, U11: con qué se pega
    if st()["picked"] != c:
        p.click_xy(*(do(f"screen({json.dumps(c)})") or (640, 300)))
    p.js("document.querySelector('.fd-mates').open = true; return 1")
    q = p.js("return [[...document.querySelectorAll('.fd-mates .fd-m')].map((e) => e.dataset.j), document.querySelector('.fd-mates summary').textContent, getComputedStyle(document.querySelector('.fd-mates summary'), '::before').content]")
    chk(q[0] and len(q[0]) == len(set(q[0])) and f"({len(q[0])})" in q[1] and "▾" in q[2], f"U10/U11: uniones sin repetir, con su cuenta y su flecha {q[1:]}")
    own = p.js(f"return {F}data().joints.find((j) => j.a.copy === j.b.copy).id")
    do(f"joint({json.dumps(own)})")
    chk(p.js("return document.querySelectorAll('#fd-side [data-f=\"solo\"]').length") == 1, "U10: una unión de la pieza consigo misma, un solo botón")
    do("joint(null)")
    do("glue(true)")
    # U7: las etiquetas de un paso se distinguen y no se cortan
    n = p.js(f"return {F}data().steps.findIndex((s) => /cierra/.test(s.title)) + 1")
    do(f"step({n})")
    q = p.js("return [...document.querySelectorAll('.fd-j')].map((e) => [e.textContent, e.querySelector('span').scrollWidth > e.querySelector('span').clientWidth + 1])")
    chk(q and len({t for t, _ in q}) == len(q) and not any(x for _, x in q), f"U7: etiquetas {q}")
    # U9: «Despiezar» sólo donde sirve
    for code, vis in (("stage(3)", True), (f"piece({json.dumps(c)}, 1)", False), (f"solo({json.dumps(c)})", False)):
        do(code)
        chk(p.js("return document.querySelector('.fd-sep').offsetParent !== null") == vis, f"U9: «Despiezar» con {code}")
    do("solo(null)")
    # U12: los modos se entienden también en estrecho
    q = p.js("return [...document.querySelectorAll('.fd-seg button')].map((b) => [b.title, b.getAttribute('aria-label')])")
    chk(len(q) == 3 and all(a and b for a, b in q), f"U12: modos con nombre {q}")
    # U5: una sola frase cuando hay franjas con línea y sin ella
    for q in p.js(f"return {F}data().parts.filter((q) => q.hinges.some((h) => h.kind === 'score' && q.hinges.some((g) => g.order === h.order && /^Sin marca/.test(g.how || '')))).map((q) => q.copies[0].id)")[:2]:
        do(f"solo({json.dumps(q)})")
        t = p.js("return document.querySelector('.fd-rows').textContent")
        chk("Sin marca" not in t and "Marca sólo las líneas azules" in t, f"U5: {q}: {t[:160]}")
        do("solo(null)")
    # U6: nada salta
    motion(True)
    do("speed(0.4)")
    do("stage(3)")
    still()
    do("step(3, true)")
    time.sleep(0.7)
    for w, code in (("«Siguiente» a medias", "document.querySelector('#fd-bottom [data-f=\"next\"]').click()"), ("«Anterior» a medias", "document.querySelector('#fd-bottom [data-f=\"prev\"]').click()")):
        d, who, fr, far = salto(code)
        chk(d < max(30, 0.4 * far), f"U6: {w}: {who} salta {d:.0f} mm en un fotograma ({fr} fotogramas)")
        time.sleep(0.5)
    motion(False)
    do("stage(3)")
    do(f"foldPart({json.dumps(c)}, 0)")
    still()
    motion(True)
    d, who, fr, far = salto("document.querySelector('.fd-stops [data-n=\"3\"]').click()")
    chk(d < max(30, 0.4 * far), f"U6: «Pegar» con una pieza desdoblada: {who} salta {d:.0f} de {far:.0f} mm ({fr} fotogramas)")
    motion(False)
    # por partes: al volver a entrar se sigue donde se dejó
    p.click("#fd-blocks")
    p.click(".fd-card.next")
    still()
    p.click('#fd-bottom [data-f="next"]')
    p.click('#fd-bottom [data-f="next"]')
    b, n = st()["block"], st()["step"]
    p.click("#fd-blocks")
    chk("Vas en el 3" in p.js("return document.querySelector('#fd-parts').textContent"), "la tarjeta dice por dónde vas")
    p.js("document.querySelector('.fd-card .at').closest('button').click(); return 1")
    still()
    chk(n == 3 and st()["block"] == b and st()["step"] == 3 and p.js("return !!document.querySelector('[data-f=\"restart\"]')"), "y se sigue ahí, con «Desde el principio» a mano")
    do("close()")
    # U3: el avión cambia mientras se cargan los datos
    p.js("window._f = window.fetch; window._n = 0; window.fetch = async (u, o) => { if (String(u).includes('/foam/fold')) { window._n++; await new Promise((r) => setTimeout(r, 1500)); } return window._f(u, o); }; window.plane.set('wing.span', 940); return 1")
    p.settle(300)
    p.js("document.querySelector('#fold-open').click(); return 1")
    chk(p.wait("document.querySelector('.fd-load [data-f=\"close\"]')", 5), "U3: el primer aviso ya trae «Cancelar»")
    p.js("setTimeout(() => window.plane.set('wing.root_chord', window.plane.design().wing.root_chord + 6), 300); return 1")
    chk(p.wait(f"{F}state().copies > 0 && !{F}state().loading", 90), "U3: si el avión cambia al cargar, se pide otra vez y se abre")
    chk(p.js("return document.querySelector('.fd-load').hidden && window._n >= 2"), "U3: y el aviso se quita")
    do("close()")
    # U15: respuesta que no es JSON
    p.js("window.fetch = (u, o) => String(u).includes('/foam/fold') ? Promise.resolve(new Response('<html>proxy', { status: 200 })) : window._f(u, o); window.plane.set('wing.span', 930); return 1")
    p.settle(300)
    p.js("document.querySelector('#fold-open').click(); return 1")
    chk(p.wait("document.querySelector('.fd-load .err')", 20) and "incompleta" in p.js("return document.querySelector('.fd-load').textContent"), "U15: respuesta rara, aviso en español")
    p.js("window.fetch = window._f; return 1")
    do("close()")
    # U16: con el avión quieto, los datos se piden solos
    p.js("window._n = 0; window.fetch = (u, o) => { if (String(u).includes('/foam/fold')) window._n++; return window._f(u, o); }; window.plane.set('wing.span', 925); return 1")
    chk(p.wait("window._n > 0", 25), "U16: los datos se piden antes de abrir")
    p.js("window.fetch = window._f; return 1")
    # U8: el botón se puede pulsar en todos los pasos
    n = p.js("return document.querySelectorAll('#steps button, .steps button, [data-step]').length") or 6
    for w, h in ((1280, 800), (1024, 768), (777, 925)):
        p.size(w, h)
        for k in range(6):
            p.js(f"window.plane.step({k}); return 1")
            p.settle(500)
            q = p.js("const b = document.querySelector('#fold-open'), r = b.getBoundingClientRect(); let n = 0; for (let i = 0; i < 25; i++) { const e = document.elementFromPoint(r.left + r.width * (0.1 + 0.2 * (i % 5)), r.top + r.height * (0.1 + 0.2 * Math.floor(i / 5))); if (e && (e === b || b.contains(e))) n++; } return n / 25")
            chk(q > 0.9, f"U8: {w}×{h}, paso {k + 1}: «Armar paso a paso» se alcanza al {100 * q:.0f} %")
    p.size(1280, 800)


real = subprocess.Popen
if GPU:
    ui_cdp.subprocess.Popen = lambda cmd, *a, **k: real(cmd[:4] + ["--enable-gpu", "--use-angle=gl-egl", "--ignore-gpu-blocklist"] + [c for c in cmd[4:] if c not in ("--use-angle=swiftshader", "--enable-unsafe-swiftshader")], *a, **k)
p = Page(URL, 1280, 800, cport=9450 + os.getpid() % 40)
ui_cdp.subprocess.Popen = real
try:
    p.key("Escape")
    motion(False)
    if RONDA2:
        load(WHAT[0])
        ronda2()
    elif VIDA:
        load(WHAT[0])
        vida()
    else:
        for w in WHAT:
            full(w)
    if not SOLO and not VIDA and not RONDA2:
        sizes()
        touch()
        calm()
        plan()
        vida()
    chk(not p.errors, f"consola limpia: {p.errors[:4]}")
    chk(not p.failed, f"sin peticiones fallidas: {p.failed[:4]}")
finally:
    p.close()
print(f"{ok} bien, {bad} mal")
sys.exit(1 if bad else 0)
