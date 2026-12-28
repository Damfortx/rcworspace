"""Simple rediseñado y las tarjetas de partes, en Chrome de verdad.
Uso: python test_simple_partes.py [URL] [pc movil simple seguro avanzado igual]     (no arranca servidor; por defecto http://127.0.0.1:8370)
«igual» compara con otro servidor (--con URL): cada opción de cada parte tiene que dar el mismo diseño, byte a byte."""
import json
import os
import re
import sys
import time

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from ui_cdp import Page  # noqa: E402

A = sys.argv[1:]
CON = A.pop(A.index("--con") + 1) if "--con" in A else None
URL = next((a for a in A if a.startswith("http")), "http://127.0.0.1:8370").rstrip("/")
EMO = re.compile(r"[\u2139\u2190\u2191\u2193-\u21ff\u2300-\u23ff\u2460-\u24ff\u25a0-\u27bf\u2900-\u297f\u2b00-\u2bff\U0001f000-\U0001faff]")
good = bad = 0


def chk(c, m, extra=""):
    global good, bad
    good, bad = good + bool(c), bad + (not c)
    if not c:
        print("  MAL", m, extra, flush=True)
    return c


def new(w, h, ui="simple", lang="es", at="#new=trainer", url=URL):
    p = Page(f"{url}/workshop{at}", w, h, mobile=w < 700 or h < 500, lang=lang, ui=ui)
    p.wait("document.documentElement.classList.contains('s-ready')", 60)
    p.settle(1000)
    if ui == "simple":
        p.js("window.plane.simple.stage(1); return 1")
    p.settle(400)
    return p


def end(p):
    chk(not p.errors and not p.failed, "errores en la consola", (p.errors[:3], p.failed[:3]))


def box(p, q):
    return p.js(f"const e = document.querySelector({json.dumps(q)}); if (!e) return null; const b = e.getBoundingClientRect(); return [b.left, b.top, b.right, b.bottom, b.width, b.height]")


def ready(p):
    p.wait("window.plane.parts.isOpen() && !window.plane.parts.busy()", 60)
    time.sleep(0.35)


def touch(p, x, y, hold):
    p.ws.call("Input.dispatchTouchEvent", type="touchStart", touchPoints=[{"x": x, "y": y}])
    time.sleep(hold)
    p.ws.call("Input.dispatchTouchEvent", type="touchEnd", touchPoints=[])
    p.pump()


OPEN = "return !!document.querySelector('#partes[open]')"


def pc():
    p = new(1440, 860)
    try:
        for q in ("layout", "form", "fuselage", "tail", "engines", "gear", "canopy", "paint"):
            b = box(p, f'#simple .ptile[data-part="{q}"]')
            chk(b and b[3] < 860 - 80, f"la parte {q} no está a la vista en el paso 1", b)
        p.click('#simple .ptile[data-part="fuselage"]')
        ready(p)
        chk(p.js("return document.querySelectorAll('#partes .pcd[data-set=fuselage]').length") == 21, "no salen los 21 cuerpos")
        b, v = box(p, "#partes"), box(p, "#view")
        chk(b[0] >= v[0] and b[2] <= v[2] and b[1] >= v[1] and b[3] <= v[3], "la hoja se sale de la vista", (b, v))
        chk(p.js("const c = document.querySelector('#partes .u-hoja-c'); const e = document.querySelectorAll('#partes .pcd[data-set=fuselage]')[8]; return e.getBoundingClientRect().bottom <= c.getBoundingClientRect().bottom + 1"), "hay que bajar para ver los nueve primeros cuerpos")
        chk(p.js("return [...document.querySelectorAll('#partes .pcd[data-set=fuselage]')].slice(0, 6).map((e) => e.dataset.val).join()") == "classic,cabin,sport,twin_boom,pod_boom,amphibian", "la doble viga y el anfibio no están arriba")
        chk(p.js("return [...document.querySelectorAll('#partes .pcd .psv')].every((e) => e.querySelector('svg path'))"), "alguna tarjeta sin dibujo")
        chk(p.js("return document.querySelector('#simple .ptile[data-part=fuselage]').getAttribute('aria-expanded')") == "true", "el botón no dice que está abierto")
        p.click('#partes [data-val="twin_boom"]')
        p.settle(700)
        chk(p.js("return window.plane.design().fuselage.kind") == "twin_boom" and p.js(OPEN), "tocar la doble viga no la pone, o cierra la hoja")
        chk(p.js("return document.querySelector('#simple .ptile[data-part=fuselage] small').textContent") == "Doble viga", "el botón no dice «Doble viga»")
        ready(p)
        chk(p.js("return document.activeElement.dataset.val") == "twin_boom", "el foco se pierde al elegir")
        p.click('#simple .ptile[data-part="tail"]')
        ready(p)
        w = p.js("const e = document.querySelector('#partes [aria-disabled=true]'); return e && e.dataset.val")
        if chk(w, "ninguna cola imposible con la doble viga"):
            k = p.js("return JSON.stringify(window.plane.design())")
            p.click(f'#partes [data-val="{w}"]')
            chk(p.js("const e = document.querySelector('.pwhy'); return e && e.innerText.length > 10") and p.js("return JSON.stringify(window.plane.design())") == k, "una opción que no va no dice por qué, o cambia el avión")
        p.key("Escape")
        time.sleep(0.3)
        chk(not p.js(OPEN) and p.js("return document.activeElement.dataset.part") == "tail", "Esc no cierra o no devuelve el foco")
        p.js("document.querySelector('#simple .ptile[data-part=form]').focus(); return 1")
        p.key("Enter", text="\r")
        ready(p)
        chk(p.js("return window.plane.parts.isOpen()") == "form", "con el teclado no se abre")
        b = p.rect("#view")
        p.drag(b[4] + 300, b[5] + 500, b[4] + 420, b[5] + 480)
        chk(p.js(OPEN), "girar el avión cierra la hoja")
        p.js("window.plane.simple.stage(2); return 1")
        time.sleep(0.4)
        chk(not p.js(OPEN) and not p.js("return document.querySelector('#view').classList.contains('parts-side')"), "la hoja se queda al cambiar de paso")
        end(p)
    finally:
        p.close()


def movil():
    for w, h in ((390, 844), (360, 640), (320, 568), (844, 390)):
        p = new(w, h)
        try:
            p.js("document.querySelector('#simple .ptile[data-part=fuselage]').scrollIntoView({ block: 'center' }); return 1")
            time.sleep(0.2)
            b = box(p, '#simple .ptile[data-part="fuselage"]')
            chk(b[4] >= 44 and b[5] >= 44, f"{w}: parte pequeña para el dedo", b)
            x, y = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
            q = '#s-view [data-s="inside"]'                                             # (las partes no llevan ayuda: su nombre lo dice)
            v = box(p, q)
            touch(p, (v[0] + v[2]) / 2, (v[1] + v[3]) / 2, 0.75)
            chk(p.js(f"return document.querySelector('{q}').getAttribute('aria-pressed')") == "false" and p.js("return window.tips.state().text"), f"{w}: mantener pulsado aprieta el botón o no enseña la ayuda")
            time.sleep(0.5)
            touch(p, x, y, 0.05)
            ready(p)
            chk(p.js(OPEN), f"{w}: un toque no abre los cuerpos")
            s, v = box(p, "#partes"), box(p, "#view")
            chk(s[0] >= 0 and s[2] <= w + 0.5 and s[3] <= h + 0.5 and s[1] >= 0, f"{w}: la hoja se sale", s)
            if h > w:
                chk(s[1] >= v[3] - 2 or s[5] <= 342, f"{w}: la hoja tapa el avión", (s, v))
            t = box(p, '#partes [data-val="twin_boom"]')
            chk(t[3] <= h, f"{w}: hay que bajar para ver la doble viga", t)
            if (w, h) == (390, 844):
                t = p.js("const c = document.querySelector('#partes .u-hoja-c'), e = document.querySelector('#partes [data-val=profile]'); e.scrollIntoView({ block: 'nearest' }); const r = e.getBoundingClientRect().bottom, q = c.getBoundingClientRect().bottom; c.scrollTop = 0; return [r, q]")
                chk(t[0] <= t[1] + 1, "390: no se llega al último cuerpo", t)
            touch(p, *p.rect('#partes [data-val="amphibian"]')[:2], 0.05)
            p.settle(900)
            chk(p.js("return window.plane.design().fuselage.kind") == "amphibian", f"{w}: no pone el anfibio")
            touch(p, *p.rect("#partes [data-cierra]")[:2], 0.05)
            time.sleep(0.4)
            chk(not p.js(OPEN), f"{w}: la X no cierra")
            chk(p.js("return document.documentElement.scrollWidth <= innerWidth"), f"{w}: la página se desliza de lado")
            end(p)
        finally:
            p.close()


def simple():
    """en los tres pasos y los tres materiales: ni un emoji, un solo botón amarillo, nada cortado"""
    for w, h in ((1366, 768), (390, 844)):
        p = new(w, h)
        try:
            for m in ("print3d", "foamboard", "balsa"):
                p.js(f"window.plane.simple.act('{m}'); return 1")
                p.settle(500)
                for s in (1, 2, 3):
                    p.js(f"window.plane.simple.stage({s}); return 1")
                    p.settle(600)
                    t = f"{w} {m} paso {s}"
                    r = p.js("""const S = [...document.querySelectorAll('#simple *, #s-view *, #bar *')].filter((e) => e.getClientRects().length), y = S.filter((e) => e.matches('button,a') && getComputedStyle(e).backgroundColor === 'rgb(255, 210, 31)');
                        const cut = S.filter((e) => e.matches('button,h2,h3,.u-op span,.u-pt span') && !e.matches('.u-lab,.vh') && !e.closest('.mpanel,.u-pt small') && (e.scrollWidth > e.clientWidth + 2) && getComputedStyle(e).display !== 'inline').map((e) => e.innerText.slice(0, 30));
                        return { text: [...document.querySelectorAll('#simple, #s-view, #bar, #foot')].map((e) => e.innerText).join(' '), y: y.map((e) => e.innerText), cut, tn: S.filter((e) => e.matches('button') && !e.innerText.trim() && !e.getAttribute('aria-label')).length }""")
                    chk(not EMO.search(r["text"]), f"{t}: emojis", EMO.findall(r["text"]))
                    chk(len(r["y"]) == 1, f"{t}: botones amarillos", r["y"])
                    chk(not r["cut"], f"{t}: textos cortados", r["cut"][:6])
                    chk(not r["tn"], f"{t}: botones sin nombre")
                    chk(not re.search(r"\bnadie\b", r["text"], re.I), f"{t}: «nadie ha…»")
            end(p)
        finally:
            p.close()


def seguro():
    """lo de seguridad y lo de Amazon, a la vista (no en una ayuda), en los dos idiomas"""
    for lang, W in (("es", ("Pésalo", "equilibrio", "dos dedos bajo las alas", "Debe quedar recto", "As an Amazon Associate I earn from qualifying purchases")), ("en", ("Weigh it", "balance", "two fingers under the wings", "It should sit level", "As an Amazon Associate I earn from qualifying purchases"))):
        p = new(390, 844, lang=lang)
        try:
            p.js("window.plane.simple.stage(3); return 1")
            p.settle(900)
            t = p.js("return document.querySelector('#simple').innerText")
            for x in W:
                chk(x in t, f"{lang}: no se ve «{x}»")
            n = p.js("const L = [...document.querySelectorAll('#simple a[href*=amazon]')]; return [L.length, L.filter((a) => /\\((paid link|enlace pagado)\\)/.test(a.innerText)).length]")
            chk(n[0] > 0 and n[0] == n[1], f"{lang}: enlaces de Amazon sin «(paid link)»", n)
            p.js("window.plane.simple.act('foamboard'); window.plane.simple.stage(2); window.plane.simple.act('how', 'laser'); return 1")
            p.settle(900)
            t = p.js("return document.querySelector('#simple').innerText")
            chk(("PVC" in t) and ("extintor" in t or "extinguisher" in t), f"{lang}: faltan a la vista los avisos del láser")
            end(p)
        finally:
            p.close()


def avanzado():
    """la fila de partes en Avanzado: se ve, se esconde, se acuerda, y Simple no se la quita"""
    p = new(1440, 860, ui="full")
    try:
        p.js("window.plane.stepId('wing'); return 1")
        p.settle(600)
        chk(p.js("return [...document.querySelectorAll('#parts .ptile')].filter((e) => e.getClientRects().length).length") == 8, "no se ve la fila de partes")
        p.click('#parts .ptile[data-part="fuselage"]')
        ready(p)
        chk(p.js(OPEN), "en Avanzado no se abren los cuerpos")
        p.click('#parts .ptile[data-part="fuselage"]')
        time.sleep(0.3)
        chk(not p.js(OPEN), "otro toque no los cierra")
        p.js("window.plane.simple.ui('simple'); return 1")
        p.settle(400)
        chk(not p.js("return [...document.querySelectorAll('#parts *')].some((e) => e.getClientRects().length)"), "la fila se ve en Simple")
        p.js("window.plane.simple.ui('full'); window.plane.stepId('wing'); return 1")
        p.settle(500)
        chk(p.js("return document.querySelectorAll('#parts .ptile').length") == 8, "pasar por Simple esconde la fila")
        p.click("#parts .phide")
        chk(p.js("return !document.querySelector('#parts .ptile') && !!document.querySelector('#parts .ptog')"), "no se puede esconder")
        p.click("#parts .ptog")
        chk(p.js("return document.querySelectorAll('#parts .ptile').length") == 8, "no vuelve a salir")
        p.js("window.plane.chooseType('fw_zagi'); return 1")
        p.settle(900)
        chk(p.js("return !document.querySelector('#parts .ptile') && !!document.querySelector('#parts .ptog')"), "ala volante: sale la fila de partes")
        end(p)
    finally:
        p.close()


def igual():
    if not CON:
        print("   (falta --con URL)")
        return
    R = []
    for u in (CON.rstrip("/"), URL):
        p = new(1280, 760, url=u)
        try:
            R.append(p.js("""const P = window.plane, out = {}, wait = async () => { for (let k = 0; k < 400 && !P.ready(); k++) await new Promise((r) => setTimeout(r, 25)); };
                for (const t of ['trainer', 'biplane', 'twin_boom', 'amphibian', 'jet_edf', 'glider']) { P.chooseType(t); await wait(); const d0 = P.design();
                  for (const g of ['layout', 'pos', 'struts', 'form', 'fuselage', 'tail', 'engines', 'cowl', 'gear', 'canopy']) for (const o of P.parts.options(g)) { P.load(JSON.parse(JSON.stringify(d0))); let ok = null; try { ok = P.parts.set(g, o.id); } catch (e) { ok = String(e); } out[`${t} ${g} ${o.id}`] = [ok, JSON.stringify(P.design())]; } }
                return out;"""))
        finally:
            p.close()
    a, b = R
    chk(set(a) == set(b) and len(a) > 200, "no son las mismas opciones", (len(a), len(b), sorted(set(a) ^ set(b))[:6]))
    dif = [k for k in a if k in b and a[k] != b[k]]
    chk(not dif, "opciones con otro resultado", dif[:8])
    print(f"   {len(a)} opciones comparadas")


T = {f.__name__: f for f in (pc, movil, simple, seguro, avanzado, igual)}
for n in [a for a in A if a in T] or T:
    g0, b0, t0 = good, bad, time.time()
    try:
        T[n]()
    except Exception as e:  # noqa: BLE001
        bad += 1
        print("  MAL", n, "se cortó:", repr(e)[:400])
    print(f"{n}: {good - g0} bien, {bad - b0} mal ({time.time() - t0:.0f} s)", flush=True)
print(f"{good} bien, {bad} mal")
sys.exit(bool(bad))
