"""Que nada se rompió con el rediseño: enlaces y guardados viejos, deshacer, teclado de principio a fin, ayudas (ratón, teclado y dedo), lector de pantalla, ampliación al 200 %, textos largos y nombres con HTML.
Uso: python test_solidez.py URL [viejos|deshacer|teclado|raton|dedo|lector|zoom|largos|html …] [--antes URL_DE_ANTES] [--shots CARPETA]      (no arranca servidor; sin partes: todas)
«viejos» necesita --antes: los enlaces y guardados se hacen con la página de antes y se abren en la nueva."""
import json
import os
import sys
import time

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
from ui_cdp import Page  # noqa: E402

A = sys.argv[1:]
arg = lambda k: A.pop(A.index(k) + 1) if k in A else None  # noqa: E731
ANTES, SH = arg("--antes"), arg("--shots")
URL = next(a for a in A if a.startswith("http")).rstrip("/")
good, bad = 0, []
MALO = '<img src=x onerror="window.__xss=1"><b>Ñandú</b> & "co"'
LARGO = "Entrenador de alas larguísimas para el club de aeromodelismo"


def ok(c, t, x=""):
    global good
    if c:
        good += 1
    else:
        bad.append(t)
        print("  MAL", t, str(x)[:600], flush=True)
    return c


def pag(w=1366, h=768, mobile=False, lang="es", ui="full", hash_="#new=trainer"):
    p = Page(f"{URL}/workshop{hash_}", w, h, mobile=mobile, lang=lang, ui=ui)
    p.wait("document.documentElement.classList.contains('s-ready') && window.shop", 60)
    p.js("localStorage.setItem('mech3d.plane.tip_seen', '1'); localStorage.setItem('mech3d.plane.assist.seen', '1')")
    p.settle(800)
    p.js("document.querySelectorAll('dialog[open]').forEach((d) => d.close()); document.querySelector('#cm-ask')?.remove()")
    if ui == "simple":
        p.js("window.plane.simple.stage(1)"); p.settle(500)                # (#new= entra en el paso 2)
    return p


def fin(p, t):
    p.pump()
    E = [e for e in p.errors if "favicon" not in e]
    ok(not E and not p.failed, t + ": consola limpia", (E[:3], p.failed[:3]))
    p.close()


def viejos():
    """enlaces y guardados hechos con la página de antes, y los diseños viejos de las pruebas"""
    D = json.load(open(os.path.join(HERE, "../v3_designs.json")))
    D = D if isinstance(D, list) else list(D.values())
    for f in ("trainer", "twin_boom", "fw_zagi", "seaplane", "triplane", "jet_edf"):
        D.append(json.load(open(os.path.join(HERE, "../designs", f + ".json"))))
    D = [d.get("design", d) for d in D if isinstance(d, dict)][:40]
    LEE = """const out = [], P = window.plane, W = async () => { await new Promise((r) => setTimeout(r, 30)); for (let i = 0; i < 300 && !P.ready(); i++) await new Promise((r) => setTimeout(r, 30)); };
      for (const d of %s) { try { P.load(d); await W(); const a = P.design(), s = P.stats(); out.push([a, s.mass_g, s.pieces, s.not_fitting, await P.simple.link()]); } catch (e) { out.push(['error', String(e).slice(0, 120)]); } } return out"""
    p = Page(ANTES + "/workshop#new=trainer", 1366, 768, lang="es", ui="full")
    try:
        p.wait("document.documentElement.classList.contains('s-ready')", 60); p.settle(500)
        a = sum((p.js(LEE % json.dumps(D[i:i + 8])) for i in range(0, len(D), 8)), [])
        # tres guardados y el avión actual, como los deja la página de antes
        p.js(f"""const P = window.plane; for (const [t, n] of [['twin_boom', ''], ['fw_zagi', 'Mi ala'], ['biplane', {json.dumps(MALO)}]]) {{ P.chooseType(t); await new Promise((r) => setTimeout(r, 900)); const i = document.querySelector('#d-name'); if (n) {{ i.value = n; i.dispatchEvent(new Event('input')); i.dispatchEvent(new Event('change')); }} document.querySelector('#f-save').click(); await new Promise((r) => setTimeout(r, 700)); }}""")
        LS = p.js("return Object.fromEntries(Object.entries(localStorage).filter(([k]) => k.startsWith('mech3d.')))")
    finally:
        p.close()
    p = pag()
    try:
        b = sum((p.js(LEE % json.dumps(D[i:i + 8])) for i in range(0, len(D), 8)), [])
        ok(len(a) == len(b) == len(D), "se abren los diseños viejos", (len(a), len(b)))
        for i, (x, y) in enumerate(zip(a, b)):
            ok(x[:4] == y[:4], f"diseño viejo {i} {D[i].get('name')}: igual que antes", (x[0] == y[0], x[1:4], y[1:4]))
        # sus enlaces, uno a uno
        for i, x in enumerate(a[:: max(1, len(a) // 8)]):
            if x[0] == "error":
                continue
            p.js("window.plane.simple.ui('simple')")
            p.js(f"location.hash = {json.dumps(x[4])}"); p.settle(1200)
            y = p.js("return window.plane.design()")
            q = lambda d: json.dumps({k: v for k, v in d.items() if k not in ("build",)}, sort_keys=True)  # noqa: E731
            ok(q(y) == q(x[0]), f"enlace viejo {i}: abre el mismo avión", (y.get("name"), x[0].get("name")))
        # los guardados
        p.js(f"localStorage.clear(); for (const [k, v] of Object.entries({json.dumps(LS)})) localStorage.setItem(k, v)")
        p.goto(URL + "/workshop"); p.wait("document.documentElement.classList.contains('s-ready')", 60); p.settle(700)
        S = json.loads(LS["mech3d.plane.saved"])
        N = p.js("return [...document.querySelectorAll('#saved-list [data-open]')].map((b) => b.dataset.open)")
        ok(sorted(N) == sorted(S), "los guardados de antes salen en el menú", (N, list(S)))
        for n in S:
            p.js(f"document.querySelector('#m-n').closest('details').open = true; [...document.querySelectorAll('#saved-list [data-open]')].find((b) => b.dataset.open === {json.dumps(n)}).click()"); p.settle(900)
            d = p.js("return window.plane.design()")
            ok(d["type"] == S[n]["design"]["type"] and d["wing"] == S[n]["design"]["wing"] and d["name"] == S[n]["design"]["name"], "abre el guardado «%s»" % n[:20], d["name"])
        ok(not p.js("return window.__xss"), "un guardado con HTML en el nombre no se ejecuta")
        fin(p, "viejos")
    finally:
        p.close()


def deshacer():
    """deshacer y rehacer con botón y con teclas, también con la hoja de partes abierta y desde un campo"""
    p = pag()
    J = "return window.plane.design()"
    try:
        d0 = p.js(J)
        p.js("window.plane.stepId('wing')"); p.settle(500); p.click('#parts .ptile[data-part="tail"]'); p.settle(900)
        ok(p.js("return document.querySelector('#partes')?.open"), "se abre la hoja de la cola")
        p.click('#partes [data-val="t"]'); p.settle(500); d1 = p.js(J)
        ok(d1 != d0, "la tarjeta cambia la cola")
        p.key("z", mods=2); p.settle(500)
        ok(p.js(J) == d0, "Ctrl+Z con la hoja abierta deshace")
        p.key("y", mods=2); p.settle(500)
        ok(p.js(J) == d1, "Ctrl+Y con la hoja abierta rehace")
        p.key("z", mods=2); p.settle(400); p.key("Escape"); p.settle(300)
        ok(not p.js("return document.querySelector('#partes')?.open"), "Esc cierra la hoja")
        ok(p.js("return document.activeElement.dataset.part") == "tail", "el foco vuelve a su botón", p.js("return document.activeElement.outerHTML.slice(0,120)"))
        p.js("window.plane.set('wing.span', 1100)"); p.settle(400)
        ok(p.js(J) != d0, "cambia la envergadura")
        p.click("#b-undo"); p.settle(400); ok(p.js(J) == d0, "el botón Deshacer")
        p.click("#b-redo"); p.settle(400); ok(p.js(J) != d0, "el botón Rehacer"); p.click("#b-undo"); p.settle(300)
        p.js("document.querySelector('#ui-sw [data-ui=simple]').click(); window.plane.simple.stage(1)"); p.settle(600)
        p.js("const r = document.querySelector('#s-span'); r.value = 1300; r.dispatchEvent(new Event('input', {bubbles:true})); r.dispatchEvent(new Event('change', {bubbles:true})); r.blur()"); p.settle(500)
        ok(p.js("return window.plane.design().wing.span") == 1300, "Simple: cambia el tamaño")
        p.key("z", mods=2); p.settle(500); ok(p.js(J) == d0, "Simple: un Ctrl+Z lo deshace entero")
        p.click('#simple .ptile[data-part="fuselage"]'); p.settle(900); p.click('#partes [data-val="twin_boom"]'); p.settle(500)
        p.key("z", mods=2); p.settle(500); ok(p.js(J) == d0, "Simple: Ctrl+Z con la hoja abierta")
        p.key("Escape")
        fin(p, "deshacer")
    finally:
        p.close()


FOCO = """const e = document.activeElement, r = e.getBoundingClientRect(), s = getComputedStyle(e), lab = e.labels && e.labels[0]; const vis = (q) => { const c = getComputedStyle(q); return c.outlineStyle !== 'none' && parseFloat(c.outlineWidth) > 0 || c.boxShadow !== 'none'; };
return { n: (e.getAttribute('aria-label') || lab && lab.innerText || e.innerText || e.title || '').trim().slice(0, 50), tag: e.nodeName, id: e.id, d: { ...e.dataset }, dentro: r.width > 0 && r.bottom > 0 && r.top < innerHeight && r.right > 0 && r.left < innerWidth, anillo: vis(e) || !!(lab && [...lab.querySelectorAll('*')].concat(lab).some(vis)) || !!(e.parentElement && vis(e.parentElement)), cuerpo: e === document.body, dlg: (e.closest('dialog') || {}).id || '' }"""


def recorre(p, n, tag):
    """n veces Tab: cada parada con nombre, a la vista y con anillo"""
    L = []
    for _ in range(n):
        p.key("Tab"); time.sleep(.05)
        f = p.js(FOCO)
        if f["cuerpo"]:
            break
        k = (f["tag"], f["id"], json.dumps(f["d"], sort_keys=True), f["n"])
        if L and k == L[0][0]:
            break
        L.append((k, f))
    ok(len(L) > 5, tag + ": hay paradas", len(L))
    for q, t in (("n", "con nombre"), ("dentro", "a la vista"), ("anillo", "con el foco visible")):
        m = [(f["tag"], f["id"], f["n"], f["d"]) for _, f in L if not f[q]]
        ok(not m, f"{tag}: cada parada, {t}", m[:6])
    return L


def teclado():
    """de principio a fin sin ratón: elegir avión, tamaño, cómo se hace, partes y bajar; y todo Avanzado con Tab"""
    p = pag(ui="simple")
    foco = lambda s: p.js(f"const e = document.querySelector({json.dumps(s)}); e.focus(); return document.activeElement === e")  # noqa: E731
    try:
        p.js("document.activeElement.blur()")
        L = recorre(p, 60, "Simple 1")
        print("   ", len(L), "paradas:", " · ".join(f["n"][:14] for _, f in L[:40]))
        # el menú
        foco(".mbtn"); p.key("Enter", text="\r"); p.settle(300)
        ok(p.js("return document.querySelector('#bar .menu').classList.contains('open') && !!document.activeElement.closest('.mpanel')"), "Intro abre el menú y entra en él")
        for _ in range(3):
            p.key("ArrowDown")
        ok(p.js("return !!document.activeElement.closest('.mpanel')"), "las flechas recorren el menú"); p.key("Escape"); p.settle(200)
        ok(p.js("return document.activeElement.matches('.mbtn') && !document.querySelector('#bar .menu.open')"), "Esc lo cierra y devuelve el foco")
        # la galería
        foco('#simple [data-s="gallery"]'); p.key("Enter", text="\r"); p.settle(1500)
        ok(p.js("return !!document.querySelector('#gal[open]') && !!document.activeElement.closest('#gal')"), "Intro abre la galería y el foco entra")
        p.key("Escape"); p.settle(400)
        ok(p.js("return !document.querySelector('#gal[open]') && document.activeElement.matches('#simple [data-s=gallery]')"), "Esc cierra la galería y el foco vuelve", p.js("return document.activeElement.outerHTML.slice(0,140)"))
        # tamaño con flechas
        a = p.js("return window.plane.design().wing.span"); foco("#s-span"); p.key("ArrowRight"); p.key("ArrowRight"); p.settle(500)
        ok(p.js("return window.plane.design().wing.span") == a + 20, "las flechas cambian el tamaño", p.js("return window.plane.design().wing.span"))
        ok(p.js("return document.activeElement.id") == "s-span", "y el foco sigue en el tamaño")
        # partes
        foco('#simple .ptile[data-part="tail"]'); p.key("Enter", text="\r"); p.settle(900)
        ok(p.js("return !!document.activeElement.closest('#partes')"), "Intro abre la hoja y el foco entra")
        p.key("Tab"); p.key("Enter", text="\r"); p.settle(600)
        ok(p.js("return document.querySelector('#partes').open && !!document.activeElement.closest('#partes')"), "elegir con Intro deja el foco en la hoja", p.js("return document.activeElement.outerHTML.slice(0,140)"))
        p.key("Escape"); p.settle(300); ok(p.js("return document.activeElement.dataset.part") == "tail", "Esc devuelve el foco a «Cola»", p.js("return document.activeElement.outerHTML.slice(0,140)"))
        # cómo se hace, siguiente paso y vuelta
        foco('#simple [data-s="foamboard"]'); p.key(" ", code="Space", text=" "); p.settle(900)
        ok(p.js("return window.plane.method()") == "foamboard", "Espacio elige foamboard"); ok(p.js("return document.activeElement.dataset.s") == "foamboard", "y el foco se queda ahí")
        foco(".s-foot .primary"); p.key("Enter", text="\r"); p.settle(1500)
        ok(p.js("return window.plane.simple.state().stage") == 2, "Intro en el amarillo pasa al paso 2"); ok(p.js("return !!document.activeElement.closest('#simple')"), "con el foco dentro del panel", p.js("return document.activeElement.outerHTML.slice(0,140)"))
        recorre(p, 60, "Simple 2 foamboard")
        p.js("document.querySelector('.s-tabs [data-v=\"3\"]').click()"); p.settle(500); p.js("document.querySelector('.s-tabs [data-v=\"3\"]').focus()"); recorre(p, 60, "Simple 3")
        # Avanzado
        foco('#ui-sw [data-ui="full"]'); p.key("Enter", text="\r"); p.settle(900)
        ok(not p.js("return document.documentElement.classList.contains('simple')"), "Intro pasa a Avanzado")
        for m in ("print3d", "foamboard"):
            p.js(f"window.plane.method('{m}'); window.plane.step(0)"); p.settle(900); p.js("document.querySelectorAll('dialog[open]').forEach((d) => d.close()); document.querySelector('.mbtn').focus()")
            L = recorre(p, 140, f"Avanzado {m}")
            print("   ", len(L), "paradas")
        p.js("window.plane.method('print3d')"); p.settle(500)
        for k in "2345":
            p.js("document.activeElement.blur()"); p.key(k); p.settle(300)
            ok(p.js("return window.plane.step()") == int(k) - 1, f"la tecla {k} va a su paso")
        p.js("document.activeElement.blur()"); p.key("c"); p.settle(200); ok(p.js("return window.plane.cutMode()"), "C empieza a cortar"); p.key("Escape"); p.settle(200); ok(not p.js("return window.plane.cutMode()"), "Esc lo deja")
        fin(p, "teclado")
    finally:
        p.close()


TIPS = """const T = [...document.querySelectorAll('[data-tip],[data-tn]')].filter((e) => { if (e.disabled || !e.checkVisibility()) return false; const r = e.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2; if (r.width < 4 || x < 0 || y < 0 || x > innerWidth || y > innerHeight) return false; const h = document.elementFromPoint(x, y); return h && (e === h || e.contains(h)) && h.closest('[data-tip],[data-tn],[title]') === e; });
window.__t = T; return T.map((e) => { const r = e.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2, (e.dataset.tn || '') + ' | ' + (e.dataset.tip || '') + ' | ' + e.innerText.trim().slice(0, 20), !!e.closest('[data-hold]')]; })"""
GLOBO = "const s = window.tips.state(), b = document.querySelector('#ayuda'), r = b.getBoundingClientRect(), q = s.on && s.on.getBoundingClientRect(); return { on: !!s.on, t: s.text, dentro: r.left >= 0 && r.top >= 0 && r.right <= innerWidth && r.bottom <= innerHeight, arriba: b.matches(':popover-open'), corta: b.scrollWidth > b.clientWidth + 1 || b.scrollHeight > b.clientHeight + 1, tapa: !!q && !(r.right <= q.left + 1 || r.left >= q.right - 1 || r.bottom <= q.top + 1 || r.top >= q.bottom - 1) }"
NOMBRE = "return [...document.querySelectorAll('[data-tn]')].filter((e) => e.checkVisibility() && !e.innerText.trim() && !e.getAttribute('aria-label')).map((e) => e.outerHTML.slice(0, 100))"


def raton():
    """cada ayuda, con el ratón de verdad: sale, entera, sin tapar su botón; con el teclado también; y Esc la quita"""
    for lang in ("es", "en"):
        p = pag(lang=lang, ui="full")
        try:
            for paso in ("wing", "print", "simple"):
                p.js("document.querySelector('#ui-sw [data-ui=simple]').click()" if paso == "simple" else f"window.plane.stepId('{paso}')"); p.settle(900)
                p.mouse("mouseMoved", 700, 640); time.sleep(.5)
                T, m = p.js(TIPS), []
                for x, y, n, _ in T:
                    p.mouse("mouseMoved", x, y); time.sleep(.09)
                    g = p.js(GLOBO)
                    if not g["on"]:
                        time.sleep(.42); g = p.js(GLOBO)
                    vacia = not g["on"] and not n.split(" | ")[1] and n.split(" | ")[0].lower() in n.split(" | ")[2].lower()      # (el nombre ya está escrito en el botón)
                    if not vacia and not (g["on"] and g["dentro"] and g["arriba"] and not g["corta"] and (not g["tapa"] or "Arrastra para cambiar el ancho" in n or "Drag to change" in n)):        # (la barra de cambiar el ancho es tan alta como la página)
                        m.append((n, g))
                ok(not m, f"ratón {lang} {paso}: {len(T)} ayudas enteras y en su sitio", m[:5])
                ok(not p.js(NOMBRE), f"{lang} {paso}: los botones de sólo icono tienen nombre", p.js(NOMBRE))
            # teclado
            p.js("window.plane.simple.stage(1)"); p.settle(600); p.js("document.querySelector('#simple [data-s=gallery]').focus()"); p.key("Tab"); time.sleep(.3)
            g = p.js(GLOBO); ok(g["on"] and g["dentro"], "con Tab sale la ayuda", g)
            ok(p.js("return document.activeElement.getAttribute('aria-describedby')") == "ayuda", "y el lector la anuncia (aria-describedby)")
            p.key("Escape"); time.sleep(.1); ok(not p.js(GLOBO)["on"], "Esc la quita")
            if lang == "en":
                ok(not p.js("return [...document.querySelectorAll('[data-tip],[data-tn]')].filter((e) => !e.closest('.langsw') && /[áéíóúñ¿¡]/i.test((e.dataset.tip || '') + (e.dataset.tn || ''))).map((e) => (e.dataset.tip || '') + '|' + (e.dataset.tn || ''))"), "en inglés no queda ayuda en español", p.js("return [...document.querySelectorAll('[data-tip],[data-tn]')].filter((e) => !e.closest('.langsw') && /[áéíóúñ¿¡]/i.test((e.dataset.tip || '') + (e.dataset.tn || ''))).map((e) => (e.dataset.tip || '') + '|' + (e.dataset.tn || '')).slice(0, 6)"))
            fin(p, f"ratón {lang}")
        finally:
            p.close()


def toca(p, x, y, ms):
    p.ws.call("Input.dispatchTouchEvent", type="touchStart", touchPoints=[{"x": x, "y": y}]); time.sleep(ms / 1000)
    r = p.js(GLOBO)
    p.ws.call("Input.dispatchTouchEvent", type="touchEnd", touchPoints=[]); time.sleep(.06)
    return r


def dedo():
    """mantener pulsado enseña la ayuda y NO aprieta; un toque corto aprieta y no enseña nada; deslizar no hace ninguna de las dos"""
    p = pag(390, 844, mobile=True, ui="simple")
    try:
        p.js("window.__c = 0; window.__m = 0; document.addEventListener('click', () => { window.__c++; }); addEventListener('contextmenu', (e) => { setTimeout(() => { if (!e.defaultPrevented) window.__m++; }, 0); }, true)")
        for paso in ("simple", "full"):
            if paso == "full":
                p.js("window.plane.simple.ui('full')"); p.settle(1000)
            T, m, ap = p.js(TIPS), [], []
            for x, y, n, _ in T:
                a, b, c = n.split(" | ")
                if not b and a.lower() in c.lower():
                    continue                                              # (sin ayuda: su nombre ya está escrito)
                p.js("document.querySelector('#cm-ask')?.remove(); window.__c = 0; window.tips.hide()"); d = p.js("return JSON.stringify(window.plane.design())")
                g = toca(p, x, y, 620)
                vacia = not g["on"] and not n.split(" | ")[1]
                if not vacia and not (g["on"] and g["dentro"] and g["arriba"] and not g["corta"] and not g["tapa"]):
                    m.append((n, g))
                if not vacia and (p.js("return window.__c") or p.js("return JSON.stringify(window.plane.design())") != d or p.js("return !!document.querySelector('dialog[open]')")):
                    ap.append(n); p.js("document.querySelectorAll('dialog[open]').forEach((d) => d.close())")
                if vacia:
                    p.js("document.querySelectorAll('dialog[open]').forEach((d) => d.close()); document.querySelectorAll('.menu.open').forEach((d) => d.classList.remove('open'))")
            ok(not m, f"dedo {paso}: {len(T)} ayudas enteras y en su sitio", m[:5]); ok(not ap, f"dedo {paso}: soltar no aprieta", ap)
        ok(not p.js("return window.__m"), "el menú del teléfono no sale encima", p.js("return window.__m"))
        # el siguiente toque sí aprieta
        p.js("window.plane.simple.ui('simple'); window.tips.hide()"); p.settle(700)
        r = p.rect('#simple [data-s="foamboard"]'); toca(p, r[0], r[1], 620); time.sleep(.5); toca(p, r[0], r[1], 60); p.settle(900)
        ok(p.js("return window.plane.method()") == "foamboard", "después de leer la ayuda, un toque corto elige")
        r = p.rect('#simple [data-s="print3d"]'); toca(p, r[0], r[1], 60); p.settle(700); ok(p.js("return window.plane.method()") == "print3d", "y otro toque corto, también")
        # deslizar desde un botón mueve la lista y no enseña ni aprieta
        r = p.rect('#simple .ptile[data-part="tail"]'); p.js("window.tips.hide()"); p.touch_drag(r[0], r[1], r[0], r[1] - 120, 12); time.sleep(.6)
        ok(not p.js(GLOBO)["on"] and not p.js("return !!document.querySelector('dialog[open]')"), "deslizar no enseña ni abre nada")
        # el menú de una pieza (mantener el dedo sobre el avión) sigue, en Avanzado, sin ayuda encima
        p.js("window.plane.simple.ui('full')"); p.settle(1000)
        c = p.js("const r = document.querySelector('#view canvas').getBoundingClientRect(), P = window.plane; for (let y = r.top + r.height * .35; y < r.bottom - 20; y += 9) for (let x = r.left + 60; x < r.right - 60; x += 9) { if (document.elementFromPoint(x, y)?.nodeName !== 'CANVAS') continue; const m = P.contextMenu(x, y); P.menuClose(); if (m) return [x, y]; } return null")
        if ok(c, "hay una pieza que tocar"):
            toca(p, c[0], c[1], 760); time.sleep(.3)
            ok(p.js("return !!document.querySelector('#ctxmenu:not([hidden]),.ctxmenu:not([hidden]),#menu-pieza[open]') || !!document.querySelector('.ci')?.checkVisibility()"), "mantener pulsada una pieza abre su menú"); ok(not p.js(GLOBO)["on"], "sin una ayuda encima")
        fin(p, "dedo")
    finally:
        p.close()


def arbol(p, tag):
    N = p.ws.call("Accessibility.getFullAXTree")["result"]["nodes"]
    pr = lambda n, k: next((q["value"].get("value") for q in n.get("properties", []) if q["name"] == k), None)  # noqa: E731
    sin = [(n["role"]["value"], n.get("backendDOMNodeId")) for n in N if not n.get("ignored") and n["role"]["value"] in ("button", "link", "checkbox", "textbox", "combobox", "slider", "spinbutton", "tab", "radio", "dialog", "menuitem", "switch", "searchbox", "menuitemradio") and not (n.get("name") or {}).get("value", "").strip()]
    q = []
    for r, b in sin[:6]:
        h = p.ws.call("DOM.getOuterHTML", backendNodeId=b)
        q.append((r, h.get("result", {}).get("outerHTML", "")[:150]))
    ok(not sin, f"lector {tag}: todo control tiene nombre", q)
    # un control escondido al lector no puede recibir el foco
    oc = p.js("return [...document.querySelectorAll('[aria-hidden=true] :is(button,a[href],input,select),[aria-hidden=true]:is(button,a[href],input,select)')].filter((e) => e.checkVisibility() && e.tabIndex >= 0).map((e) => e.outerHTML.slice(0, 120))")
    ok(not oc, f"lector {tag}: nada con foco escondido", oc[:4])
    # aria-controls, -labelledby y -describedby apuntan a algo; ids sin repetir
    ro = p.js("return [...document.querySelectorAll('[aria-labelledby],[aria-describedby],[aria-controls]')].filter((e) => e.checkVisibility()).flatMap((e) => ['aria-labelledby', 'aria-describedby', 'aria-controls'].flatMap((a) => (e.getAttribute(a) || '').split(/\\s+/).filter((i) => i && !document.getElementById(i)).map((i) => a + '=' + i + ' en ' + e.outerHTML.slice(0, 80))))")
    ok(not ro, f"lector {tag}: las referencias existen", ro[:4])
    du = p.js("const c = {}; for (const e of document.querySelectorAll('[id]')) if (!e.closest('svg')) c[e.id] = (c[e.id] || 0) + 1; return Object.entries(c).filter(([, n]) => n > 1)")
    ok(not du, f"lector {tag}: ids sin repetir", du)
    el = p.js("return [...document.querySelectorAll('.u-seg button,.seg button,.u-op,.u-tc,.pcd,.u-tg')].filter((e) => e.checkVisibility() && !['aria-pressed', 'aria-selected', 'aria-checked', 'aria-current'].some((a) => e.hasAttribute(a))).map((e) => e.outerHTML.slice(0, 130))")
    ok(not el, f"lector {tag}: lo elegido se dice", el[:5])


def lector():
    p = pag(ui="simple")
    try:
        for m in ("print3d", "foamboard", "balsa"):
            p.js(f"window.plane.method('{m}')" if m != "balsa" else "await new Promise((r) => { window.plane.balsa.pick(r); setTimeout(r, 1500); })", raise_=False); p.settle(1000); p.js("document.querySelectorAll('dialog[open]').forEach((d) => d.close())")
            for k in (1, 2, 3):
                p.js(f"window.plane.simple.ui('simple'); document.querySelector('.s-tabs [data-v=\"{k}\"]').click()"); p.settle(700); arbol(p, f"Simple {m} {k}")
            p.js("window.plane.simple.ui('full')"); p.settle(600)
            for i in range(p.js("return document.querySelectorAll('#steps [data-step]').length")):
                p.js(f"window.plane.step({i}); document.querySelectorAll('#step-body details').forEach((d) => {{ d.open = true; }})"); p.settle(500); arbol(p, f"Avanzado {m} {i + 1}")
        p.js("window.plane.method('print3d')"); p.settle(700)
        for n, s in (("menú", "document.querySelector('.mbtn').click()"), ("galería", "window.plane.gallery.open({})"), ("compras", "window.shop.open()"), ("donar", "window.community.donate()"), ("sugerir", "window.community.open()"), ("partes", "window.plane.parts.open('engines')"), ("colores", "window.plane.parts.open('paint')"), ("servos", "document.querySelector('#rail [data-rail=servos]').click()"), ("comunidad", "await window.shared.open('mine')")):
            p.js(s, raise_=False); p.settle(1300); arbol(p, n); p.js("document.querySelectorAll('dialog[open]').forEach((d) => d.close()); document.querySelectorAll('.menu.open').forEach((d) => d.classList.remove('open')); window.plane.radio.close && document.body.classList.contains('radio-on') && window.plane.radio.close()"); p.settle(300)
        fin(p, "lector")
    finally:
        p.close()


CABE = """const W = innerWidth, o = []; if (document.documentElement.scrollWidth > W + 1) o.push('la página: ' + document.documentElement.scrollWidth);
const root = [...document.querySelectorAll('dialog[open]')].pop() || document.body;
for (const e of root.querySelectorAll('button,select,input,summary,a[href],h2,h3,p,label')) { if (!e.checkVisibility() || e.closest('.vh')) continue; const r = e.getBoundingClientRect(); if (!r.width || !r.height) continue; let sc = false, tapa = false; for (let x = e.parentElement; x && x !== document.body; x = x.parentElement) { const c = getComputedStyle(x); if (/auto|scroll/.test(c.overflowX) && x.scrollWidth > x.clientWidth + 1) sc = true; if (c.position === 'fixed' && (c.left === '-9999px')) tapa = true; } if (!sc && !tapa && (r.right > W + 1.5 || r.left < -1.5)) o.push((e.id || e.innerText || e.className || '').slice(0, 30) + ' ' + Math.round(r.left) + '…' + Math.round(r.right)); }
return o"""


def pantallas(p, tag, sh=None):
    """las pantallas principales, una a una: que nada se salga a lo ancho"""
    for n, s in [(f"simple {k}", f"window.plane.simple.ui('simple'); document.querySelector('.s-tabs [data-v=\"{k}\"]').click()") for k in (1, 2, 3)] + [("partes", "window.plane.simple.ui('simple'); document.querySelector('.s-tabs [data-v=\"1\"]').click(); window.plane.parts.open('fuselage')")] + [(f"avanzado {i + 1}", f"window.plane.simple.ui('full'); window.plane.step({i})") for i in (0, 1, 4, 5)] + [("menú", "document.querySelector('.mbtn').click()"), ("compras", "document.querySelectorAll('.menu.open').forEach((d) => d.classList.remove('open')); window.shop.open()"), ("galería", "window.plane.gallery.open({})")]:
        p.js("document.querySelectorAll('dialog[open]').forEach((d) => d.close())"); p.js(s, raise_=False); p.settle(800)
        o = p.js(CABE); ok(not o, f"{tag} {n}: nada se sale", o[:5])
        if sh:
            p.shot(os.path.join(sh, f"{tag.replace(' ', '_')}_{n.replace(' ', '_')}.png"))
    p.js("document.querySelectorAll('dialog[open]').forEach((d) => d.close())")


def zoom():
    """1366×768 y 1280×1024 al 200 %: media pantalla de ancho y de alto, con ratón"""
    for w, h, l in ((683, 384, "es"), (640, 512, "en")):
        p = pag(w, h, lang=l, ui="simple")
        try:
            p.ws.call("Emulation.setDeviceMetricsOverride", width=w, height=h, deviceScaleFactor=2, mobile=False); p.settle(500)
            pantallas(p, f"zoom {w}", SH)
            # y se puede llegar al botón amarillo de cada paso
            for k in (1, 2, 3):
                p.js(f"window.plane.simple.ui('simple'); document.querySelector('.s-tabs [data-v=\"{k}\"]').click()"); p.settle(500)
                r = p.rect(".s-foot .primary"); ok(r and p.js(f"return !!document.elementFromPoint({r[0]}, {r[1]})?.closest('.s-foot .primary')"), f"zoom {w}: se llega al botón del paso {k}", r)
            fin(p, f"zoom {w}")
        finally:
            p.close()


def largos():
    """un nombre de 60 letras sin sitio, en los dos idiomas, en teléfono y en computador"""
    for w, h, mob in ((360, 640, True), (1366, 768, False)):
        for l in ("es", "en"):
            p = pag(w, h, mobile=mob, lang=l, ui="simple")
            try:
                for nom in (LARGO, "Superentrenadorextralargodeenvergaduraenormeysinespacios1234"):
                    p.js(f"const i = document.querySelector('#d-name'); i.value = {json.dumps(nom)}; i.dispatchEvent(new Event('input')); i.dispatchEvent(new Event('change'))"); p.settle(500)
                    p.js("window.plane.simple.ui('simple'); window.plane.simple.stage(1)"); p.settle(600)
                    ok(p.js("return document.querySelector('#simple .s-plane h2').innerText.replace(/\\s+/g, ' ').trim()") == nom, "el nombre largo sale tal cual", p.js("return document.querySelector('#simple .s-plane h2').innerText"))
                    pantallas(p, f"largo {w} {l}", SH if nom == LARGO else None)
                fin(p, f"largo {w} {l}")
            finally:
                p.close()


def html():
    """nombres con HTML en todo lo que escribe la persona: ni se ejecuta ni se pinta como etiqueta"""
    for l in ("es", "en"):
        p = pag(lang=l, ui="simple")
        M = json.dumps(MALO)
        limpio = lambda t: ok(not p.js("return window.__xss") and not p.js("return document.querySelectorAll('img[src=x]').length"), f"html {l}: {t}")  # noqa: E731
        try:
            p.js(f"const i = document.querySelector('#d-name'); i.value = {M}; i.dispatchEvent(new Event('input')); i.dispatchEvent(new Event('change'))"); p.settle(500)
            nom = p.js("return window.plane.design().name"); ok(nom.startswith("<img"), "el nombre queda como se escribió", nom)
            ok(p.js("return document.querySelector('#simple .s-plane h2').innerText").startswith("<img"), "y se lee entero en el panel"); limpio("panel Simple")
            for n, s in (("guardar", "document.querySelector('#f-save').click()"), ("menú", "document.querySelector('.mbtn').click(); document.querySelector('.m-mios').open = true"), ("partes", "window.plane.parts.open('tail')"), ("compras", "window.shop.open()"), ("comunidad", "await window.shared.open('mine')"), ("publicar", "document.querySelector('#sh-page .go')?.click()"),
                         ("fuera", "document.querySelectorAll('dialog[open]').forEach((d) => d.close()); await window.shared.close()"), ("avanzado", "window.plane.simple.ui('full')"), ("piezas", "document.querySelectorAll('#inspect-tabs button')[1]?.click()"), ("servos", "document.querySelector('#rail [data-rail=servos]').click()"), ("simple", "window.plane.radio.close(); window.plane.simple.ui('simple')"),
                         ("foam", "window.plane.method('foamboard')"), ("armar", "await window.plane.fold.open()"), ("cerrar", "window.plane.fold.close()"), ("compartir", "document.querySelector('#b-share').click()"), ("balsa", "window.plane.balsa.pick(() => {})")):
                p.js(s, raise_=False); p.settle(900); limpio(n)
            # en una ayuda y en un aviso
            p.js("document.querySelectorAll('dialog[open]').forEach((d) => d.close())")
            r = p.js(f"""const de = (n) => performance.getEntriesByType('resource').map((x) => x.name).find((x) => x.includes('/' + n)), pide = window.M3D_I ? (n) => M3D_I('./' + n) : (n) => import(de(n)), m = await pide('tips.js'), u = await pide('ui.js'), b = document.createElement('button'), N = {M};
              const box = document.createElement('div'); box.innerHTML = `<button ${{m.tip(u.esc(N), {{ n: N }})}}>x</button>`; document.body.append(box); const e = box.firstElementChild; m.show(e); const t = document.querySelector('#ayuda'), a = [t.querySelectorAll('img,b b').length, t.textContent.includes('onerror'), e.attributes.length];
              m.hide(); const e2 = document.createElement('i'); e2.title = N; document.body.append(e2); m.show(e2); a.push(t.querySelectorAll('img').length); m.hide(); a.push(e2.title === N);
              u.toast(N, 'ok'); u.status(N); const h = (await pide('hoja.js')).hoja({{ id: 'h-x', t: N }}); a.push(document.querySelectorAll('#toasts img,#status img,#h-x img').length); h.close(); box.remove(); e2.remove(); return a""")
            ok(r[0] == 0 and r[3] == 0 and r[4] is True and r[5] == 0, "ayuda, aviso, estado y título de hoja: texto, no etiquetas", r); limpio("ayudas y avisos")
            fin(p, f"html {l}")
        finally:
            p.close()


if __name__ == "__main__":
    P = {f.__name__: f for f in (viejos, deshacer, teclado, raton, dedo, lector, zoom, largos, html)}
    if SH:
        os.makedirs(SH, exist_ok=True)
    for n in [a for a in A if a in P] or list(P):
        t0 = time.time()
        if n == "viejos" and not ANTES:
            print("viejos: falta --antes"); continue
        try:
            P[n]()
        except Exception as e:  # noqa: BLE001
            ok(False, n + ": se paró", e)
        print(f"{n}: {time.time() - t0:.0f} s · {good} bien, {len(bad)} mal", flush=True)
    sys.exit(bool(bad))
