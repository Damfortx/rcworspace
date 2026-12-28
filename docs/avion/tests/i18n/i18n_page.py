"""Recorrido de la página en inglés (lo usa ../test_i18n.py page). Tras cada pantalla apunta lo que el motor no supo traducir y lo que se ve con palabras españolas."""
import json
import os
import re
import time

SCAN = r"""
const E = i18n.engine(), out = i18n.misses().map(([a, b]) => ['motor', a, b]); E.clearMisses();
const free = new Set(FREE), bad = (t) => E.looksSpanish(t).filter((w) => w.length > 2 && !free.has(w)).length || (t.match(/\p{L}+/gu) || []).some((x) => x.length > 3 && x !== x.toUpperCase() && !E.known(x) && !free.has(x.toLowerCase())) || /[¿¡ñáéíóú]/i.test(t);
const w = document.createTreeWalker(document, 4); let n;
while ((n = w.nextNode())) { const p = n.parentElement; if (!p || /^(SCRIPT|STYLE)$/.test(p.nodeName) || p.closest('[translate="no"]')) continue; if (bad(n.data)) out.push(['texto ' + (p.id ? '#' + p.id : p.className && p.className.baseVal === undefined ? '.' + String(p.className).split(' ')[0] : p.nodeName), n.data, '']); }
for (const a of ['title', 'placeholder', 'aria-label', 'alt', 'label', 'aria-valuetext']) document.querySelectorAll(`[${a}]`).forEach((e) => { if (!e.closest('[translate="no"]') && bad(e.getAttribute(a))) out.push([a, e.getAttribute(a), '']); });
document.querySelectorAll('input:not([type=range]):not([type=number]):not([type=checkbox])').forEach((e) => { const v = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').get.call(e); if (v && !/^#|^on$/.test(v) && bad(v)) out.push(['input ' + e.id, v, '']); });
return out;
"""


def t_page(G):
    from ui_cdp import Page
    URL, SH, ONLY, TY, note, fail, HERE = (G[k] for k in ("URL", "SH", "ONLY", "TY", "note", "fail", "HERE"))
    p = Page(URL, 1366, 768, lang=None)
    p.ws.s.settimeout(180)                                    # (si Chrome se queda sin memoria, que la prueba falle en vez de esperar siempre)
    js = p.js
    n = [0]
    scan_js = SCAN.replace("FREE", json.dumps(sorted(G["FREE"])))

    def design(t, size="def"):
        return json.load(open(os.path.join(HERE, "designs", t + ".json")))["designs"][size]

    def see(name, shot=False):
        n[0] += 1
        for kind, t, tr in js(scan_js) or []:
            if re.search(r"zzzz|^LiPo$|\b[a-z0-9]+-[a-z]{2,3}\b", t) or name.startswith("perfil") and not re.search(r"[áéíóúñ¿]", t) and not G["E"]().VES.intersection(re.findall(r"[a-z]{4,}", t.lower())):
                continue                                                        # (nombres de perfil: clarky-il, «AG24 Bubble Dancer»…)
            else:
                note(f"{name} · {kind}", t, tr)
        if SH and shot:
            p.shot(os.path.join(SH, re.sub(r"\W+", "_", name) + ".png"))

    def load(t, method="print3d", size="def"):
        js(f"window.plane.load({json.dumps(design(t, size))}); window.plane.method('{method}'); return 1")
        p.settle(500)

    def opened():
        js("document.querySelectorAll('#step-body details, #right details').forEach((d) => { d.open = true; }); return 1")

    def clicks(sel, name, wait=0.2, limit=40, back=None):
        """pulsa uno a uno los botones de `sel` y mira cada pantalla"""
        for i in range(min(limit, js(f"return document.querySelectorAll({json.dumps(sel)}).length") or 0)):
            js(f"const b = document.querySelectorAll({json.dumps(sel)})[{i}]; if (b && !b.disabled) b.click(); return 1")
            time.sleep(wait)
            see(f"{name} {i + 1}")
            if back:
                js(back)

    # ---------------------------------------------------------------- grupos
    def pasos():
        for t in ("trainer", "fw_zagi", "biplane"):
            for m in ("print3d", "foamboard"):
                load(t, m)
                for i in range(6 if t != "fw_zagi" else 5):
                    js(f"window.plane.step({i}); return 1")
                    p.settle(200)
                    opened()
                    time.sleep(0.2)
                    see(f"pasos {t} {m} {i + 1}", True)
        load("trainer")
        for mode in ("solid", "skeleton", "geodesic", "shell"):
            js(f"window.plane.ctrl.structure('wing', '{mode}'); return 1")
            p.settle(200)
            opened()
            see("pasos estructura " + mode)
        for k in ("rod", "strip", "printed", "tube"):
            js(f"try {{ window.plane.ctrl.sparKind('wing', 0, '{k}'); }} catch (e) {{}} return 1")
            p.settle(150)
            see("pasos larguero " + k)
        for t in ("flap", "spoiler", "flaperon"):
            js(f"try {{ window.plane.addControl('{t}'); }} catch (e) {{}} return 1")
            p.settle(150)
            opened()
            see("pasos mando " + t)

    def menus():
        load("trainer")
        clicks("#bar .mbtn", "menu cabecera")
        js("document.body.click(); return 1")
        for m in ("xray", "ribs", "joints", "section", "layers", "bed", "finish", "solid"):
            js(f"try {{ window.plane.viewMode('{m}'); }} catch (e) {{}} return 1")
            time.sleep(0.4)
            see("vista " + m, m in ("section", "bed"))
        js("window.plane.viewMode('solid'); return 1")
        for t in ("trainer", "seaplane", "jet_edf", "fw_zagi", "biplane"):
            load(t)
            ids = js("return window.plane.pieces().map((x) => x.id)")
            seen = set()
            for i in ids:
                k = re.sub(r"\d+|_[RL]\b", "", i)
                if k in seen:
                    continue
                seen.add(k)
                js(f"window.plane.select({json.dumps(i)}); return 1")
                time.sleep(0.12)
                see(f"ficha {t} {i}", k == "wing")
            js("window.plane.select(null); return 1")
            r = js("const b = document.querySelector('#view canvas').getBoundingClientRect(); return [b.left, b.top, b.width, b.height]")
            done = set()
            for v in ("iso", "top"):
                js(f"window.plane.view('{v}'); return 1")
                time.sleep(0.6)
                for a in range(3, 18):
                    for b in range(3, 14):
                        x, y = r[0] + r[2] * a / 20, r[1] + r[3] * b / 16
                        q = js(f"return window.plane.pickAt({x}, {y})")
                        if not q or q["element"] in done:
                            continue
                        done.add(q["element"])
                        js(f"window.plane.contextMenu({x}, {y}); document.querySelectorAll('.cx-sub, [data-sub]').forEach((e) => e.click()); return 1")
                        time.sleep(0.12)
                        see(f"menú {t} {q['element']}", q["element"] == "wing")
                        js("try { window.plane.menuPick('Medidas y ajustes'); } catch (e) { window.plane.menuClose(); } return 1")
                        time.sleep(0.15)
                        see(f"tarjeta {t} {q['element']}", q["element"] == "wing")
                        js("window.plane.propsClose(); window.plane.menuClose(); return 1")

    def galeria():
        js("window.plane.gallery.open(); return 1")
        time.sleep(1)
        see("galería", True)
        clicks("dialog[open] [data-cat]", "galería categoría")
        js("const b = document.querySelector('dialog[open] [data-cat]'); if (b) b.click(); return 1")
        clicks("dialog[open] [data-id], dialog[open] [data-t]", "galería avión", 0.25, 10)          # (los textos de todos los tipos ya los mira «texts»; aquí, cómo quedan)
        js("const i = document.querySelector('dialog[open] input[type=search], dialog[open] input[type=text]'); if (i) { i.value = 'glider'; i.dispatchEvent(new Event('input', {bubbles: true})); } return 1")
        time.sleep(0.5)
        see("galería buscar", True)
        js("const i = document.querySelector('dialog[open] input[type=search], dialog[open] input[type=text]'); if (i) { i.value = 'zzzz'; i.dispatchEvent(new Event('input', {bubbles: true})); } return 1")
        time.sleep(0.5)
        see("galería vacía")
        js("window.plane.gallery.close(); return 1")

    def partes():
        for t in ("trainer", "seaplane", "fw_zagi"):
            load(t)
            js("window.plane.parts.toggle(true); return 1")
            for b in js("return [...document.querySelectorAll('[data-part]')].map((x) => x.dataset.part)"):
                js(f"window.plane.parts.open({json.dumps(b)}); return 1")
                p.wait("!window.plane.parts.busy()", 20)
                see(f"partes {t} {b}", b == "wing")
                js("document.querySelectorAll('[data-set], [data-scheme], [data-pal]').forEach((b) => { b.dispatchEvent(new PointerEvent('pointerover', {bubbles: true})); window.__s = (window.__s || []); window.__s.push((document.querySelector('.pdesc') || {}).innerText || ''); }); return 1")
                see(f"partes {t} {b} ayuda")
            js("window.plane.parts.close(); return 1")

    def perfiles():
        load("trainer")
        js("window.plane.step(0); return 1")
        time.sleep(0.3)
        js("const b = [...document.querySelectorAll('#step-body [data-af], #step-body .afbtn, #step-body [data-act]')].find((e) => /af/.test(e.dataset.act || '') || e.dataset.af || /afbtn/.test(e.className)); if (b) b.click(); return 1")
        time.sleep(1)
        see("perfiles", True)
        if not js("return document.querySelector('#af-dlg').open"):
            fail("no se abrió el diálogo de perfiles")
            return
        clicks("#af-dlg [data-id]", "perfil", 0.25, 14)
        js("const i = document.querySelector('#af-dlg input'); i.value = 'zzzz'; i.dispatchEvent(new Event('input', {bubbles: true})); return 1")
        time.sleep(0.5)
        see("perfiles vacío")
        js("document.querySelector('#af-dlg').close(); return 1")

    def foam():
        for t in ("trainer", "biplane", "fw_zagi"):
            load(t, "foamboard")
            js("await window.plane.foamPlans(); window.plane.plansView({open: true}); return 1")
            time.sleep(0.6)
            opened()
            see(f"planos {t}", True)
            for q in js("const s = await window.plane.foamPlans(); return s.parts.map((x) => x.id)")[:60]:
                js(f"window.plane.plansView({{select: {json.dumps(q)}}}); return 1")
                time.sleep(0.08)
                see(f"planos {t} {q}")
            js("window.plane.plansView({select: null, open: false}); window.plane.step(3); return 1")
            time.sleep(1.5)
            opened()
            clicks("#step-body [data-wg], #step-body .wg button", f"alas {t}", 0.25, 25)
            see(f"alas {t}", True)

    def doblado():
        for t in ("trainer", "biplane", "fw_zagi"):
            load(t, "foamboard")
            js("await window.plane.foamPlans(); await window.plane.fold.open(); return 1")
            if not p.wait("!window.plane.fold.state().loading", 90):
                fail("doblado no abre " + t)
                continue
            s = js("return window.plane.fold.state()")
            for v in (0, 1, 2, 3):
                js(f"window.plane.fold.stage({v}); return 1")
                see(f"doblado {t} parada {v}", v == 2)
            for i in range(1, s["steps"] + 1):
                js(f"window.plane.fold.step({i}); return 1")
                see(f"doblado {t} paso {i}", i == 3)
            js("window.plane.fold.showParts(true); return 1")
            see(f"doblado {t} partes", True)
            for b in js("return window.plane.fold.parts().map((x) => x.id)"):
                k = js(f"return window.plane.fold.block({json.dumps(b)}).steps")
                for i in range(1, min(int(k or 1), 40) + 1):
                    js(f"window.plane.fold.step({i}); return 1")
                    see(f"doblado {t} {b} pasito {i}")
            for c in js("return window.plane.fold.data().parts.map((x) => x.copies[0].id)")[:40]:
                js(f"window.plane.fold.solo({json.dumps(c)}); return 1")
                see(f"doblado {t} sola {c}")
            js("window.plane.fold.solo(null); return 1")
            js("const h = document.querySelector('[data-f=\"help\"]'); if (h) h.click(); return 1")
            see(f"doblado {t} ayuda", True)
            js("window.plane.fold.close(); return 1")

    def trazado():
        for t in ("trainer", "fw_zagi"):
            load(t, "foamboard")
            js("window.plane.trace.open(); return 1")
            p.wait("!window.plane.trace.state().loading", 90)
            see(f"trazado {t} antes", True)
            js("window.plane.trace.start(); return 1")
            s = js("return window.plane.trace.state()")
            for sh in range(1, s["sheets"] + 1):
                k = js(f"return window.plane.trace.sheet({sh}).steps")
                for i in range(1, k + 1):
                    js(f"window.plane.trace.step({i}); return 1")
                    see(f"trazado {t} {sh}/{i}", sh == 1 and i in (3, 9))
            clicks("#trace [data-t]", f"trazado {t} botón", 0.15, 12)
            h = js("return i18n.html(window.plane.trace.measures())")
            G["scan"](f"trazado {t} hoja de medidas", re.findall(r">([^<>]+)<", re.sub(r"(?s)<style.*?</style>", "", h)))
            js("window.plane.trace.close(); return 1")

    def servos():
        for t in ("trainer", "fw_zagi", "sport"):
            for m in ("print3d", "foamboard"):
                load(t, m)
                js("window.plane.radio.open(); return 1")
                time.sleep(0.5)
                see(f"servos {t} {m} vacío", True)
                js("await window.plane.radio.auto(); await window.plane.radio.settled(); return 1")
                for tab in js("return [...document.querySelectorAll('.radio [data-tab], [data-rtab], .rtabs button')].map((b) => b.dataset.tab || b.dataset.rtab)") or ["place", "wire", "test"]:
                    js(f"try {{ window.plane.radio.tab({json.dumps(tab)}); }} catch (e) {{}} return 1")
                    time.sleep(0.4)
                    js("document.querySelectorAll('details').forEach((d) => { d.open = true; }); return 1")
                    see(f"servos {t} {m} {tab}", True)
                    if tab == "place":
                        for q in js("return window.plane.radio.check().servos.map((x) => x.id)"):
                            js(f"window.plane.radio.select({json.dumps(q)}); return 1")
                            time.sleep(0.15)
                            see(f"servos {t} {m} {q}")
                for st in ({"ail": 1}, {"ele": -1}, {"rud": 1}, {"thr": 1}, {"ail": -1, "ele": 1, "rud": -1}, {}):
                    js(f"window.plane.radio.stick({json.dumps(st)}); window.plane.radio.step(0.1); return 1")
                    see(f"servos {t} {m} palanca {st}")
                js("window.plane.radio.close(); return 1")

    def picasim():                                             # (nunca se pulsa instalar ni abrir)
        load("trainer")
        js("if (window.picasim) window.picasim.open(); return 1")
        time.sleep(1.5)
        see("picasim", True)
        js("if (window.picasim) window.picasim.close(); return 1")

    def avisos():
        load("trainer")
        for k, v in (("wing.x", 20), ("wing.x", 420), ("mass.target_g", 300), ("mass.target_g", 4000), ("print.bed.0", 60), ("htail.on", False), ("vtail.on", False), ("fuselage.on", False), ("wing.airfoil", "zzz-1"), ("wing.tip_chord", 400)):
            js(f"window.plane.set('{k}', {json.dumps(v)}); return 1")
            p.settle(250)
            see(f"avisos {k}={v}")
            js("window.plane.undo(); return 1")
        for t in ("jet_edf", "floatplane", "airliner"):
            load(t)
            for k, v in (("engine.prop_d", 400), ("gear.kind", "tricycle"), ("htail.z", 150), ("wing.span", 300), ("wing.span", 3500)):
                js(f"try {{ window.plane.set('{k}', {json.dumps(v)}); }} catch (e) {{}} return 1")
                p.settle(250)
                see(f"avisos {t} {k}={v}")
        js("window.plane.undo(); window.plane.redo(); window.plane.autoCuts(); window.plane.cutMode(true); return 1")
        see("avisos cortar", True)
        js("window.plane.cutMode(false); return 1")

    def tipos():
        for t in TY:
            for m in ("print3d", "foamboard"):
                for size in ("def", "min", "max"):
                    load(t, m, size)
                    js("window.plane.step(4); return 1")
                    p.settle(150)
                    opened()
                    see(f"tipo {t} {m} {size}", size == "def" and m == "print3d")
                    js("window.plane.step(0); return 1")

    def idioma():
        load("trainer")
        js("window.__a = document.body.innerText; await i18n.set('es'); return 1")
        time.sleep(0.4)
        if not js("return /Alas/.test(document.querySelector('#steps').innerText) && document.documentElement.lang === 'es'"):
            fail("al pasar a español no vuelve el texto original")
        if SH:
            p.shot(os.path.join(SH, "idioma_es.png"))
        js("await i18n.set('en'); return 1")
        time.sleep(0.4)
        if not js("return /Wings/.test(document.querySelector('#steps').innerText) && /Alas/.test(document.querySelector('#steps').textContent)"):
            fail("al volver a inglés no se traduce, o el programa deja de leer su español")

    def sencillo():
        """modo Sencillo (simple.js): primera visita, los tres pasos con impresora y con foamboard, y sus tamaños de pantalla"""
        js("window.plane.gallery.close(); const b = document.querySelector('[data-ui=\"simple\"]'); if (b) b.click(); return 1")
        time.sleep(0.6)
        if not js("return !!document.querySelector('#simple')"):
            fail("no está el modo Sencillo")
            return
        for t in ("trainer", "biplane", "fw_zagi", "jet_edf"):
            for m in ("print3d", "foamboard"):
                load(t, m)
                for s in (1, 2, 3):
                    js(f"const b = document.querySelector('#simple [data-s=\"stage\"][data-v=\"{s}\"]'); if (b) b.click(); return 1")
                    p.settle(400)
                    if m == "foamboard" and s == 2:
                        p.wait("!document.querySelector('#simple .spin')", 40)
                    see(f"sencillo {t} {m} {s}", t == "biplane")
                    clicks('#simple [data-s="mat"], #simple [data-s="thick"], #simple [data-s="how"], #simple .ptile, #s-view button', f"sencillo {t} {m} {s} botón", 0.3, 12)

    def movil():
        """primera visita y modo Sencillo en ordenador, tableta y teléfono"""
        for k, (w, h) in enumerate(((1366, 768), (820, 1180), (390, 844))):
            p.size(w, h, w < 500)
            js("addEventListener('pagehide', () => localStorage.clear()); localStorage.clear(); return 1")
            p.goto(URL + f"?ui=simple&v={k}")
            time.sleep(2)
            see(f"visita {w} elegir", True)
            js("const L = [...document.querySelectorAll('dialog[open] button')], b = L.find((x) => /Usar este/.test(x.textContent)); if (b) b.click(); return 1")
            time.sleep(1.5)
            see(f"visita {w} tamaño", True)
            js("const b = document.querySelector('#s-start [data-m=\"foamboard\"]'); if (b) b.click(); return 1")
            time.sleep(1.5)
            for n in (1, 2, 3):
                js(f"const b = document.querySelector('#simple [data-s=\"stage\"][data-v=\"{n}\"]'); if (b) b.click(); return 1")
                time.sleep(1)
                see(f"visita {w} paso {n}", True)
        p.size(1366, 768)

    ALL = dict(idioma=idioma, sencillo=sencillo, movil=movil, pasos=pasos, menus=menus, galeria=galeria, partes=partes, perfiles=perfiles, foam=foam, doblado=doblado, trazado=trazado, servos=servos, picasim=picasim, avisos=avisos, tipos=tipos)
    try:
        js("const b = document.querySelector('[data-ui=\"full\"]'); if (b) b.click(); return 1")      # (cada grupo recorre todas las opciones; el Sencillo tiene el suyo)
        for k in (ONLY.split(",") if ONLY else ALL):
            t0, a = time.time(), len(G["found"])
            js("document.querySelectorAll('dialog[open]').forEach((d) => d.close()); return 1")
            try:
                ALL[k]()
            except RuntimeError as e:
                fail(f"{k}: {str(e)[:400]}")
            print(f"  {k}: {n[0]} pantallas, {len(G['found']) - a} sin traducir, {time.time() - t0:.0f} s", flush=True)
        for e in dict.fromkeys(p.errors):
            fail("consola: " + e[:300])
        print("  motor:", js("return JSON.stringify(i18n.stats())"))
    finally:
        p.close()
