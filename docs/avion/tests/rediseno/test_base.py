"""La base del rediseño en Chrome de verdad: barra, menú, ayudas (ratón, teclado, dedo), hojas, campos.
Uso: python test_base.py [URL] [--shots CARPETA]      (no arranca servidor; por defecto http://127.0.0.1:8361)"""
import json
import os
import sys
import time

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from ui_cdp import Page  # noqa: E402

A = sys.argv[1:]
SH = A[A.index("--shots") + 1] if "--shots" in A else None
URL = next((a for a in A if a.startswith("http")), "http://127.0.0.1:8361").rstrip("/")
good = bad = 0


def chk(c, m, extra=""):
    global good, bad
    good, bad = good + bool(c), bad + (not c)
    if not c:
        print("  MAL", m, extra, flush=True)
    return c


def new(w, h, ui="simple", lang="es", at="#new=trainer"):
    p = Page(f"{URL}/workshop{at}", w, h, mobile=w < 700 or h < 500, lang=lang, ui=ui)
    p.wait("document.documentElement.classList.contains('s-ready') && document.querySelector('#sh-tabs button')", 60)
    p.settle(1200)
    p.js("window.plane.simple.stage(1)" if ui == "simple" else "window.plane.stepId('wing')")
    p.settle(500)
    return p


def shot(p, n):
    if SH:
        p.shot(f"{SH}/{n}.png")


TIP = "window.tips.state().text"
SEEN = "(q) => { const e = document.querySelector(q); return !!e && e.getClientRects().length > 0 && getComputedStyle(e).visibility !== 'hidden'; }"


def seen(p, q):
    return p.js(f"return ({SEEN})({json.dumps(q)})")


def touch(p, x, y, hold):
    p.ws.call("Input.dispatchTouchEvent", type="touchStart", touchPoints=[{"x": x, "y": y}])
    time.sleep(hold)
    p.ws.call("Input.dispatchTouchEvent", type="touchEnd", touchPoints=[])
    p.pump()


def fits(p, tag, q="#bar"):
    """nada se sale ni se pisa en la barra"""
    r = p.js(f"""const L = [...document.querySelectorAll('{q}>*')].filter((e) => e.getClientRects().length && e.offsetWidth > 1 && !e.matches('.grow')).map((e) => [e.id || e.className, e.getBoundingClientRect()]).sort((a, b) => a[1].left - b[1].left);
      const o = []; for (let i = 0; i < L.length; i++) {{ if (L[i][1].right > innerWidth + .5 || L[i][1].left < -.5) o.push('fuera ' + L[i][0]); if (i && L[i][1].left < L[i - 1][1].right - .5) o.push(L[i - 1][0] + ' pisa ' + L[i][0]); }}
      if (document.documentElement.scrollWidth > innerWidth) o.push('la página se desliza de lado'); const V = document.querySelector('#view'); if (V && V.getClientRects().length && V.getBoundingClientRect().width > innerWidth + 1) o.push('el avión se sale'); return o;""")
    chk(not r, f"barra {tag}", r)


def pc():
    p = new(1440, 860)
    try:
        chk(p.js("return document.querySelectorAll('#bar i[data-ic]').length") == 0, "quedan huecos de icono sin dibujo")
        chk(p.js("return document.querySelector('#m-nom').textContent") == "Entrenador 1 m", "el nombre no sale en la barra")
        p.click(".menu .mbtn"); time.sleep(.3)
        chk(p.js("return document.querySelector('.mbtn').getAttribute('aria-expanded')") == "true", "aria-expanded")
        for q in ("#b-gallery", "#f-new", "#f-save", "#f-download", "#f-upload", "#f-model", "#sh-menu", "#cm-shop", ".m-mios summary", ".tplbox summary", ".m-home", "#d-name"):
            chk(seen(p, q), "falta en el menú: " + q)
        shot(p, "pc_menu")
        p.click("#d-name"); p.js("document.querySelector('#d-name').select()"); p.type("Zeta"); chk(p.js("return document.querySelector('#m-nom').textContent + '|' + window.plane.design().name") == "Zeta|Zeta", "cambiar el nombre")
        p.key("Enter"); time.sleep(.2); chk(not seen(p, "#m-panel"), "Enter en el nombre no cierra el menú")
        p.click(".menu .mbtn"); time.sleep(.2); p.click("#f-save"); time.sleep(.4); chk(not seen(p, "#m-panel"), "guardar no cierra el menú")
        p.click(".menu .mbtn"); time.sleep(.2); chk(p.js("return document.querySelector('#m-n').textContent") == "1", "cuántos aviones guardados")
        p.click(".m-mios summary"); time.sleep(.3); chk(seen(p, "#saved-list [data-open]"), "no se ve el guardado"); shot(p, "pc_mios")
        p.key("Escape"); time.sleep(.2); chk(not seen(p, "#m-panel") and p.js("return document.activeElement.className").startswith("mbtn"), "Esc cierra y devuelve el foco")
        # ayudas con ratón
        r = p.rect("#b-share"); p.mouse("mouseMoved", r[0], r[1]); time.sleep(.2); chk(p.js(f"return {TIP}") == "", "la ayuda sale demasiado pronto")
        time.sleep(.4); chk("Compartir" in p.js(f"return {TIP}") and "Reddit" in p.js(f"return {TIP}"), "ayuda con ratón", p.js(f"return {TIP}")); shot(p, "pc_ayuda")
        b = p.js("const b = document.querySelector('#ayuda').getBoundingClientRect(); return [b.left, b.top, b.right, b.bottom]"); chk(b[0] >= 0 and b[2] <= 1440 and b[3] <= 860, "la ayuda se sale", b)
        r = p.rect("#b-undo"); p.mouse("mouseMoved", r[0], r[1]); time.sleep(.2); chk("Deshacer" in p.js(f"return {TIP}") and "Ctrl+Z" in p.js(f"return {TIP}"), "segunda ayuda seguida, con su tecla", p.js(f"return {TIP}"))
        # un title de los de siempre: sale en el globo, no se pierde y no hay dos
        p.js("const e = document.querySelector('[data-s=fit]'); e.removeAttribute('data-tn'); e.title = 'Ver el avión entero'; return 1")       # (un title de los viejos)
        r = p.rect("[data-s=fit]"); p.mouse("mouseMoved", r[0], r[1]); time.sleep(.6); chk("entero" in p.js(f"return {TIP}") and p.js("return document.querySelector('[data-s=fit]').getAttribute('title')") is None, "title en el globo")
        p.mouse("mouseMoved", 900, 500); time.sleep(.2); chk(p.js("return document.querySelector('[data-s=fit]').getAttribute('title')") == "Ver el avión entero" and p.js(f"return {TIP}") == "", "el title vuelve a su sitio")
        # teclado
        p.js("document.querySelector('.logo').focus()"); names = []
        for _ in range(9):
            p.key("Tab"); time.sleep(.12); names.append(p.js(f"return {TIP}"))
        chk(any("Deshacer" in n for n in names) or any("Compartir" in n for n in names), "ayuda con Tab", names)
        p.js("document.querySelector('#b-undo').focus()"); p.key("Tab"); time.sleep(.1); had = p.js(f"return {TIP}"); p.key("Escape"); time.sleep(.1); chk(had and p.js(f"return {TIP}") == "", "Esc quita la ayuda", had)
        # dentro de una ventana (dialog) la ayuda va por encima
        p.js("window.plane.gallery.open({})"); time.sleep(1); r = p.js("const e = [...document.querySelectorAll('#gal [title],#gal [data-tip]')].find((x) => x.getClientRects().length && x.nodeName === 'BUTTON'); if (!e) return null; e.scrollIntoView({block:'center'}); const b = e.getBoundingClientRect(); return [b.left + b.width / 2, b.top + b.height / 2]")
        if r:
            p.mouse("mouseMoved", r[0], r[1]); p.wait(f"{TIP}", 6); chk(p.js("const T = document.querySelector('#ayuda'); return T.matches(':popover-open') || !!T.closest('dialog[open]')"), "la ayuda queda debajo de la galería"); shot(p, "pc_ayuda_galeria")
        p.js("window.plane.gallery.close()"); time.sleep(.4)
        # hoja
        p.js("const m = await import(performance.getEntriesByType('resource').map((e) => e.name).find((n) => /icons\\.js/.test(n)).replace('icons.js', 'hoja.js')); window.__h = m.hoja({ id: 'zz', t: 'Prueba', by: document.querySelector('#b-share'), html: '<button class=\"u-mi\">Uno</button><button class=\"u-mi\">Dos</button>', close: () => { window.__c = 1; } })"); time.sleep(.3)
        b = p.js("const b = document.querySelector('#zz').getBoundingClientRect(); return [b.left, b.top, b.right, b.bottom]"); chk(b[0] >= 0 and b[2] <= 1440 and b[1] > 40, "hoja junto al botón", b); shot(p, "pc_hoja")
        p.key("Escape"); time.sleep(.2); chk(p.js("return window.__c === 1 && !document.querySelector('#zz').open"), "Esc cierra la hoja")
        for w, h in ((1920, 1000), (1366, 700), (1280, 720), (1240, 720), (1100, 720), (1024, 768), (900, 700), (830, 700)):
            for ui in ("simple", "full"):
                p.size(w, h); p.js(f"window.plane.simple.ui('{ui}')"); time.sleep(.5); fits(p, f"{w} {ui}"); shot(p, f"bar_{w}_{ui}")
        p.pump(); chk(not p.errors, "errores en la consola", p.errors[:4])
    finally:
        p.close()


def avanzado():
    p = new(1440, 860, "full")
    try:
        chk(p.js("return document.querySelector('#b-export-top').innerText.trim()") == "Piezas", "botón de bajar (impresora)")
        left = p.js("return [...document.querySelectorAll('#step-body .fld[data-p] .help')].map((e) => e.textContent.slice(0, 60))"); chk(not left, "quedan explicaciones de campos a la vista", left)
        chk(p.js("return document.querySelectorAll('#step-body .u-lab[data-tip]').length") > 0, "ningún campo tiene ayuda")
        r = p.rect("#step-body .u-lab[data-tip]"); p.mouse("mouseMoved", r[4] + 6, r[1]); time.sleep(.6); chk(len(p.js(f"return {TIP}")) > 10, "ayuda del nombre de un campo"); shot(p, "adv_campo")
        for m, t in (("foamboard", "Planos"), ("balsa", "Archivos|Plantillas"), ("print3d", "Piezas")):
            p.click(f"#fab-sel [data-fab={m}]"); p.settle(1500); got = p.js("return document.querySelector('#b-export-top').innerText.trim()"); chk(got in t.split("|") and p.js("return window.plane.method()") == m, f"{m}: botón de bajar", got); fits(p, m)
        shot(p, "adv")
        p.click(".menu .mbtn"); time.sleep(.2); p.click("#f-tipo"); time.sleep(.5); chk(seen(p, ".typeask"), "Convertir en ala volante no pregunta"); p.js("document.querySelector('[data-act=type-cancel]').click()")
        p.click(".menu .mbtn"); time.sleep(.2); p.click("#b-parts"); time.sleep(.6); chk(p.js("return window.plane.parts.isOpen()"), "Cambiar partes no abre"); p.js("window.plane.parts.close()")
        p.pump(); chk(not p.errors, "errores en la consola", p.errors[:4])
    finally:
        p.close()


def movil():
    for ui in ("simple", "full"):
        p = new(390, 844, ui)
        try:
            p.js("const a = document.querySelector('#cm-ask'); if (a) a.remove()")
            r = p.rect("#b-share"); url = p.js("window.__n = 0; document.querySelector('#b-share').addEventListener('click', () => window.__n++); return 1")
            touch(p, r[0], r[1], .7); time.sleep(.15); chk("Compartir" in p.js(f"return {TIP}") and p.js("return window.__n") == 0, "mantener pulsado: ayuda sin apretar", [p.js(f"return {TIP}"), p.js("return window.__n"), url]); shot(p, f"m_{ui}_ayuda")
            b = p.js("const b = document.querySelector('#ayuda').getBoundingClientRect(); return [b.left, b.top, b.right, b.bottom]"); chk(b[0] >= 0 and b[2] <= 390 and b[1] >= 0, "la ayuda se corta", b)
            time.sleep(.5); touch(p, r[0], r[1], .05); time.sleep(.3); chk(p.js("return window.__n") == 1, "un toque corto sí aprieta", p.js("return window.__n"))
            p.js("document.querySelectorAll('dialog[open]').forEach((d) => d.close())")
            chk(seen(p, "#b-don") == (ui == "full"), "Donar a la vista sólo en Avanzado")
            r = p.rect(".menu .mbtn"); touch(p, r[0], r[1], .05); time.sleep(.5)
            for q in ("#ui-sw", "#b-gallery", "#f-save", "#f-model", "#b-redo", ".m-lang", "#sh-tabs [data-tab=com]", "#sh-tabs [data-tab=mine]", ".m-home", "#cm-pc", "#sh-menu", "#cm-shop"):
                chk(seen(p, q), f"{ui}: falta en ☰ {q}")
            chk(seen(p, "#fab-sel") == (ui == "full") and seen(p, "#cm-m") == (ui == "full"), f"{ui}: cómo se hace y sugerencias en el menú")
            low = p.js("return [...document.querySelectorAll('#bar button, #bar summary, #bar .m-home')].filter((e) => e.getClientRects().length && e.getBoundingClientRect().height < 40).map((e) => e.id || e.className + e.innerText)"); chk(not low, "botones bajos", low)
            shot(p, f"m_{ui}_menu"); p.js("document.querySelector('#m-panel').scrollTop = 9999"); time.sleep(.2); shot(p, f"m_{ui}_menu2")
            touch(p, 195, 40, .05); time.sleep(.4); chk(not seen(p, "#m-panel"), "tocar fuera no cierra el menú")
            r = p.rect(".menu .mbtn"); touch(p, r[0], r[1], .05); time.sleep(.4); r = p.rect("#sh-tabs [data-tab=com]"); touch(p, r[0], r[1], .05); time.sleep(1); chk(seen(p, "#sh-page") and seen(p, "#sh-tabs [data-tab=taller]"), "Comunidad se abre y tiene vuelta"); fits(p, f"{ui} comunidad"); shot(p, f"m_{ui}_com")
            r = p.rect("#sh-tabs [data-tab=taller]"); touch(p, r[0], r[1], .05); time.sleep(.6); chk(not seen(p, "#sh-page") and seen(p, "#b-undo"), "vuelta al taller")
            for w, h in ((360, 740), (320, 640), (844, 390)):
                p.size(w, h, True); time.sleep(.5); fits(p, f"{w} {ui}"); shot(p, f"m_{w}_{ui}")
            p.pump(); chk(not p.errors, "errores en la consola", p.errors[:4])
        finally:
            p.close()


def ingles():
    p = new(1280, 720, "simple", "en")
    try:
        chk(p.js("return document.querySelector('#m-nom').textContent") == "Trainer 1 m", "nombre en inglés", p.js("return document.querySelector('#m-nom').textContent"))
        p.click(".menu .mbtn"); time.sleep(.3); shot(p, "en_menu"); t = p.js("return document.querySelector('#m-panel').innerText"); chk(not any(x in t for x in ("Guardar", "Abrir", "Bajar", "Mis ", "Avión", "Cambiar", "Página", "pronto")), "español en el menú", t); p.key("Escape")
        r = p.rect("#b-share"); p.mouse("mouseMoved", r[0], r[1]); time.sleep(.6); chk("on Reddit" in p.js(f"return {TIP}"), "ayuda en inglés", p.js(f"return {TIP}")); p.mouse("mouseMoved", 700, 500)
        p.click(".langsw [data-l=es]"); time.sleep(.6); chk(p.js("return document.querySelector('#m-nom').textContent") == "Entrenador 1 m" and p.js("return document.documentElement.lang") == "es", "cambiar de idioma")
        left = p.js("i18n.set('en'); await new Promise((r) => setTimeout(r, 500)); return i18n.misses().map((x) => x[0]).slice(0, 30)"); print("  sin traducir:", left)
        p.pump(); chk(not p.errors, "errores en la consola", p.errors[:4])
    finally:
        p.close()


for f in [x for x in A if x in ("pc", "avanzado", "movil", "ingles")] or ["pc", "avanzado", "movil", "ingles"]:
    print(f, flush=True)
    globals()[f]()
print(good, "bien,", bad, "mal")
sys.exit(bool(bad))
