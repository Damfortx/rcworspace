"""Avanzado después del rediseño, en Chrome de verdad: columna de pasos, iconos de la vista, paneles, menú de una pieza y el teléfono.
Uso: python test_avanzado.py [URL] [pc|movil|materiales] [--shots CARPETA]      (no arranca servidor)"""
import json
import os
import sys
import time

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from ui_cdp import Page  # noqa: E402

A = sys.argv[1:]
SH = A[A.index("--shots") + 1] if "--shots" in A else None
URL = next((a for a in A if a.startswith("http")), "http://127.0.0.1:8380").rstrip("/")
good = bad = 0


def chk(c, m, extra=""):
    global good, bad
    good, bad = good + bool(c), bad + (not c)
    if not c:
        print("  MAL", m, extra, flush=True)
    return c


def new(w, h):
    p = Page(f"{URL}/workshop#new=trainer", w, h, mobile=w < 700 or h < 500, lang="es", ui="full")
    p.wait("document.documentElement.classList.contains('s-ready') && document.querySelector('#rail [data-rail]')", 60)
    p.js("window.plane.stepId('wing'); const a = document.querySelector('#cm-ask'); if (a) a.remove(); localStorage.setItem('mech3d.plane.tip_seen', '1')")
    p.settle(900)
    return p


def touch(p, q, hold=.05):
    x, y = (p.rect(q)[:2] if isinstance(q, str) else q)
    p.ws.call("Input.dispatchTouchEvent", type="touchStart", touchPoints=[{"x": x, "y": y}])
    time.sleep(hold)
    p.ws.call("Input.dispatchTouchEvent", type="touchEnd", touchPoints=[])
    p.pump()
    time.sleep(.45)


# lo que se ve: símbolos que hacen de icono, botones amarillos, botones con sólo icono y sin nombre, contraste (texto sobre su fondo opaco más cercano)
LOOK = r"""const EMO = /[\u{1F000}-\u{1FAFF}\u2600-\u27BF\u2190-\u21FF\u25A0-\u25FF\u2B00-\u2BFF\u23E9-\u23FA\u2139\u2295\u2297]/u, seen = (e) => e.getClientRects().length && getComputedStyle(e).visibility !== 'hidden' && +getComputedStyle(e).opacity > .05;
const roots = [...document.querySelectorAll('#bar,#rail,#left,#right,#vtop,#vside,#vtel,#v-tel,.vpanel,.vcard,#m-partes,dialog[open]')].filter(seen), all = new Set(roots.flatMap((r) => [r, ...r.querySelectorAll('*')]));
const rgb = (s) => (s.match(/[\d.]+/g) || []).map(Number), lum = (c) => { const f = (v) => { v /= 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }; return .2126 * f(c[0]) + .7152 * f(c[1]) + .0722 * f(c[2]); };
const back = (e) => { const L = []; for (let x = e; x; x = x.parentElement) { const c = rgb(getComputedStyle(x).backgroundColor); if (c.length > 2 && (c[3] ?? 1) > 0) { L.push(c); if ((c[3] ?? 1) === 1) break; } } let b = [15, 26, 39]; for (const c of L.reverse()) { const a = c[3] ?? 1; b = b.map((v, i) => v * (1 - a) + c[i] * a); } return b; };
const o = { emo: [], noname: [], low: [], cta: 0 };
for (const e of all) { if (!seen(e) || e.closest('svg') || e.disabled) continue; const own = [...e.childNodes].filter((n) => n.nodeType === 3).map((n) => n.textContent).join('').trim();
  if (own && EMO.test(own)) o.emo.push(own.slice(0, 40));
  if (e.nodeName === 'BUTTON') { if (getComputedStyle(e).backgroundColor === 'rgb(255, 210, 31)') o.cta++; const shut = e.closest('details:not([open])') && !e.closest('summary'); if (!(shut ? e.textContent : e.innerText).trim() && !e.getAttribute('aria-label') && !e.getAttribute('title')) o.noname.push(e.outerHTML.slice(0, 90)); }
  if (own && !e.closest(':disabled,[aria-disabled=true]')) { const s = getComputedStyle(e), b = back(e), c = rgb(s.color), a = c[3] ?? 1, f = c.slice(0, 3).map((v, i) => v * a + b[i] * (1 - a)), x = [lum(f), lum(b)].sort((p, q) => q - p), k = (x[0] + .05) / (x[1] + .05), big = parseFloat(s.fontSize) >= 24 || parseFloat(s.fontSize) >= 18.6 && +s.fontWeight >= 700; if (k < (big ? 3 : 4.5)) o.low.push([own.slice(0, 30), +k.toFixed(2)]); } }
return o;"""


def look(p, tag):
    r = p.js(LOOK)
    chk(not r["emo"], f"{tag}: símbolos a la vista", r["emo"][:6])
    chk(not r["noname"], f"{tag}: botones sin nombre", r["noname"][:4])
    chk(not r["low"], f"{tag}: contraste por debajo de AA", r["low"][:8])
    chk(r["cta"] <= 1, f"{tag}: más de un botón amarillo", r["cta"])
    if SH:
        p.shot(os.path.join(SH, tag.replace(" ", "_") + ".png"))


def pressed(p, q):
    return p.js(f"return document.querySelector({json.dumps(q)}).getAttribute('aria-pressed')") == "true"


def vis(p, q):
    return p.js(f"const e = document.querySelector({json.dumps(q)}); return !!e && e.getClientRects().length > 0")


def pc():
    p = new(1440, 860)
    try:
        for i, k in enumerate(("wing", "tail", "fuse", "power", "cuts", "print")):
            p.click(f"#steps [data-step='{i}']")
            time.sleep(.3)
            chk(p.js("return window.plane.stepId()") == k and p.js("return document.querySelector('#steps [aria-current=step]').dataset.step") == str(i), f"paso {k}")
            look(p, f"pc paso {k}")
        chk(pressed(p, "#vmodes [data-mode=solid]"), "en «Imprimir» se ven las piezas")
        p.click("#steps [data-step='0']")
        time.sleep(.3)
        chk(pressed(p, "#vmodes [data-look=paint]"), "en «Alas» se ve pintado")
        p.click("#vmodes [data-mode=solid]")
        chk(pressed(p, "#vmodes [data-mode=solid]") and not pressed(p, "#vmodes [data-look=paint]"), "«Piezas» quita la pintura")
        for m in ("xray", "struct", "joints", "section", "layers", "bed"):
            p.click(f"#vmodes [data-mode={m}]")
            time.sleep(.35)
            chk(p.js("return window.plane.viewMode()") == m and pressed(p, f"#vmodes [data-mode={m}]"), f"vista {m}")
        look(p, "pc cama")
        p.click("#vmodes [data-look=paint]")
        chk(p.js("return window.plane.viewMode()") == "solid" and pressed(p, "#vmodes [data-look=paint]"), "volver a «Pintado»")
        for v in ("top", "side", "front", "iso"):
            p.click(f"#vbar [data-view={v}]")
            chk(pressed(p, f"#vbar [data-view={v}]"), f"mirar {v}")
        p.click("#v-explode"); time.sleep(.6)
        chk(p.js("return window.plane.explode()") and vis(p, "#v-amount"), "separar, con su deslizador")
        p.click("#v-explode"); time.sleep(.6)
        chk(not p.js("return window.plane.explode()") and not vis(p, "#v-amount"), "juntar")
        p.click("#v-legend"); time.sleep(.3)
        p.click("#h-leyenda [data-leg=skin]")
        chk(p.js("return window.plane.legend('skin')") is False, "la leyenda esconde la piel")
        look(p, "pc leyenda")
        p.click("#h-leyenda [data-leg=skin]"); p.key("Escape")
        p.click("#v-how"); time.sleep(.2); chk(vis(p, "#h-how"), "«Cómo se maneja»"); p.key("Escape")
        p.click("#v-cut"); time.sleep(.3); chk(p.js("return window.plane.cutMode() && window.plane.stepId()") == "cuts" and vis(p, "#cut-banner"), "cortar aquí"); p.click("#cut-exit")
        for k in ("equilibrio", "datos", "piezas"):
            p.click(f"#inspect-tabs [data-ins={k}]"); time.sleep(.4)
            p.js("document.querySelectorAll('#right details').forEach((d) => { d.open = true; })"); time.sleep(.3)
            look(p, f"pc {k}")
        # paneles: plegar deja la columna; suelto y de vuelta
        p.click("#left [data-pact=fold]"); time.sleep(.4)
        chk(vis(p, "#rail") and not vis(p, "#step-body"), "plegado: queda la columna")
        p.click("#steps [data-step='1']"); time.sleep(.4); chk(vis(p, "#step-body"), "tocar un paso lo abre")
        p.click("#right [data-pact=fold]"); time.sleep(.4); p.click("#right [data-pact=unfold]"); time.sleep(.3); chk(vis(p, "#assembly"), "el de la derecha también")
        p.click("#left [data-pact=float]"); time.sleep(.4); chk(p.js("return document.querySelector('#left').classList.contains('pfloat')"), "ventana suelta"); p.click("#left [data-pact=float]")
        # puesto a mano: sale el botón de volver a automático, y vuelve
        p.js("window.plane.stepId('wing')"); a = p.js("return window.plane.design().wing.root_chord")
        p.js("window.plane.set('wing.root_chord', 210)"); time.sleep(.4)
        q = ".fld[data-p='wing.root_chord'] .as-man-b"
        chk("Recomendado" in (p.js(f"return document.querySelector(\"{q}\").dataset.tip") or ""), "lo puesto a mano dice lo recomendado")
        p.click(q); time.sleep(.5); chk(p.js("return window.plane.design().wing.root_chord") == a, "y vuelve a automático")
        # menú del botón derecho y tarjeta
        p.js("window.plane.view('iso')"); p.settle(1500)
        for _ in range(3):
            h = p.js("""const c = document.querySelector('#view canvas'), r = c.getBoundingClientRect(); for (let y = r.top + 90; y < r.bottom - 110; y += 9) for (let x = r.left + 60; x < r.right - 20; x += 9) { if (document.elementFromPoint(x, y) !== c) continue; const h = window.plane.pickAt(x, y); if (h && h.element === 'wing') return [x, y]; } return null;""")
            p.click_xy(h[0], h[1], "right"); time.sleep(.4)
            if vis(p, "#pctx .ci"):
                break
        look(p, "pc menu")
        b = p.js("const b = document.querySelector('#pctx').getBoundingClientRect(); return [b.top, b.bottom]"); chk(b[0] >= 58 and b[1] <= 860, "el menú no se mete bajo la barra", b)
        for old in ("Propiedades", "Agregar flap", "Ver sola", "Info", "Ocultar piel y ver refuerzos"):
            chk(p.js(f"try {{ const L = window.plane.menuItems(); return L.length > 20; }} catch (e) {{ return false; }}"), f"menú abierto para «{old}»")
        p.js("window.plane.menuPick('Propiedades')"); time.sleep(.4); look(p, "pc tarjeta"); chk(bool(p.js("return window.plane.propsCard()")), "tarjeta de medidas"); p.js("window.plane.propsClose()")
        # la línea de estado sale y se va
        p.js("window.plane.undo()"); time.sleep(.3); chk(p.js("return document.querySelector('#foot').classList.contains('on')"), "el aviso sale"); time.sleep(5.6); chk(not p.js("return document.querySelector('#foot').classList.contains('on')"), "y se va")
        p.pump(); chk(not p.errors, "errores en la consola", p.errors[:4])
    finally:
        p.close()


def movil():
    p = new(390, 844)
    try:
        chk(vis(p, "#b-don"), "«Donar» a la vista")
        for k, q in (("partes", "#m-partes [data-part=fuselage]"), ("piezas", "#assembly .part"), ("equilibrio", "#balance-lab .lab-read"), ("datos", "#stats .dt")):
            touch(p, f"#rail [data-rail={k}]"); chk(vis(p, q) and not vis(p, "#step-body"), f"pestaña {k}"); look(p, f"movil {k}")
            low = p.js("return [...document.querySelectorAll('#bar button,#rail button,#m-partes button,#right button:not(.u-lab),#v-tel,#vtel button')].filter((e) => { const b = e.getBoundingClientRect(); return b.width && b.top >= 0 && b.bottom <= innerHeight && b.left >= 0 && b.right <= innerWidth && (b.height < 40 || b.width < 40); }).map((e) => (e.id || e.className) + ' ' + Math.round(e.offsetWidth) + '×' + Math.round(e.offsetHeight))"); chk(not low, f"{k}: botones pequeños", low[:6])
        touch(p, "#steps [data-step='2']"); chk(vis(p, "#step-body") and p.js("return window.plane.stepId()") == "fuse", "del dato a un paso"); look(p, "movil cuerpo")
        touch(p, "#v-tel"); n = p.js("return document.querySelectorAll('#h-vista [data-k]').length"); chk(n >= 17, "«Vista» lo tiene todo", n); look(p, "movil vista")
        touch(p, "#h-vista [data-k='m:xray']"); chk(p.js("return window.plane.viewMode()") == "xray" and not vis(p, "#h-vista"), "rayos X desde «Vista»")
        touch(p, "#v-tel"); touch(p, "#h-vista [data-k=look]"); chk(p.js("return window.plane.viewMode()") == "solid", "pintado desde «Vista»")
        touch(p, "#v-tel"); touch(p, "#h-vista [data-k=big]"); chk(p.js("return document.body.classList.contains('stage')") and vis(p, "#stage"), "ampliar, con su salida"); touch(p, "#stage"); chk(vis(p, "#rail"), "volver de ampliar")
        # mantener pulsado: en un botón, la ayuda; en una pieza, su menú
        touch(p, "#rail [data-rail=servos]", .7); chk(p.js("return window.tips.state().text") != "" and not p.js("return document.body.classList.contains('radio-on')"), "mantener pulsado un botón: ayuda, sin apretarlo")
        p.js("window.tips.hide(); window.plane.view('iso')"); p.settle(1800)
        h = p.js("""const c = document.querySelector('#view canvas'), r = c.getBoundingClientRect(); for (let y = r.top + 70; y < r.bottom - 10; y += 6) for (let x = r.left + 60; x < r.right - 60; x += 6) { if (document.elementFromPoint(x, y) !== c) continue; const h = window.plane.pickAt(x, y); if (h && h.element === 'wing') return [x, y]; } return null;""")
        touch(p, h, .8); chk(vis(p, "#pctx .ci") and p.js("return window.tips.state().text") == "", "mantener pulsada una pieza: su menú, sin ayuda encima"); look(p, "movil menu")
        touch(p, "#pctx [data-cierra]"); chk(not vis(p, "#pctx .ci"), "la X cierra el menú")
        touch(p, "#rail [data-rail=servos]"); time.sleep(1); chk(vis(p, "#radio-open") and vis(p, "#radio-panel"), "servos"); touch(p, "#radio-open"); chk(vis(p, "#rail") and vis(p, "#step-body"), "volver de servos")
        for w, hh in ((360, 740), (320, 640), (844, 390)):
            p.size(w, hh, True); time.sleep(.6)
            chk(p.js("return document.documentElement.scrollWidth <= innerWidth && document.querySelector('#step-body').scrollWidth <= document.querySelector('#step-body').clientWidth + 1"), f"{w}: nada se sale"); look(p, f"movil {w}")
        p.size(1280, 720); time.sleep(.6); chk(p.js("return document.querySelector('#rail').parentElement.id") == "left" and vis(p, "#vtop"), "de vuelta a pantalla grande", p.js("return [innerWidth, document.body.className, document.querySelector('#view').className, document.querySelector('#rail').parentElement.id]"))
        p.pump(); chk(not p.errors, "errores en la consola", p.errors[:4])
    finally:
        p.close()


def materiales():
    p = new(1440, 860)
    try:
        for m, last in (("foamboard", "foam-plans"), ("balsa", "balsa-files"), ("print3d", "print")):
            p.click(f"#fab-sel [data-fab={m}]"); p.settle(2500)
            p.js("const h = document.querySelector('#trace-how [data-close],.howbox .x,.howbox button[aria-label=Cerrar]'); if (h) h.click()")
            if m != "print3d":
                chk(vis(p, "#foam-inside") and vis(p, "#vmodes [data-look=paint]") and not vis(p, "#vmodes [data-mode=bed]"), f"{m}: sólo «Pintado» y «Por dentro»")
                p.click("#foam-inside"); chk(pressed(p, "#foam-inside"), f"{m}: por dentro"); p.click("#foam-inside")
                p.click("#v-legend"); time.sleep(.2); chk(p.js("return document.querySelector('#view').classList.contains('leg-on')"), f"{m}: leyenda"); p.click("#v-legend")
            n = p.js("return document.querySelectorAll('#steps button').length"); p.click(f"#steps [data-step='{n - 1}']"); p.settle(700); chk(p.js("return window.plane.stepId()") == last, f"{m}: último paso", p.js("return window.plane.stepId()"))
            p.click("#steps [data-step='0']"); time.sleep(.3)
        for t in ("fw_zagi", "biplane", "twin"):
            p.js(f"window.plane.chooseType('{t}')"); p.settle(1500)
            for i in range(6):
                p.js(f"window.plane.step({i}); document.querySelectorAll('#step-body details').forEach((d) => {{ d.open = true; }})"); time.sleep(.35)
                if i < 4:
                    look(p, f"{t} paso {i + 1}")
                w = p.js("const b = document.querySelector('#step-body'); return [b.scrollWidth - b.clientWidth, /NaN|undefined/.test(b.innerText)]"); chk(w[0] <= 1 and not w[1], f"{t} paso {i + 1}: se sale o texto roto", w)
        p.pump(); chk(not p.errors, "errores en la consola", p.errors[:4])
    finally:
        p.close()


for f in [x for x in A if x in ("pc", "movil", "materiales")] or ["pc", "movil", "materiales"]:
    print(f, flush=True)
    globals()[f]()
print(good, "bien,", bad, "mal")
sys.exit(bool(bad))
