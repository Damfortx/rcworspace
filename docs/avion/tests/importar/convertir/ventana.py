"""Pruebas de la ventana «Convertir» en Chrome, con ratón y teclado de verdad.   python ventana.py <raíz> <url> <modelo.stl|.glb…> <parte,parte…|todo> [carpeta de capturas]
Partes: hacer cambios cancelar guardar fugas teclado anchos salidas telefono no"""
import json, os, re, signal, sys, tempfile, time, traceback
RAIZ = os.path.abspath(sys.argv[1]); sys.path.insert(0, os.path.join(RAIZ, "docs/avion/tests")); import ui_cdp  # noqa: E402
signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))      # así se ejecuta el finally y no queda ningún Chrome suelto
def subir(p, m):
    """Abre la ventana de importar con el modelo y espera «Colocación» ya medido."""
    p.js("window.planeImport.open(); return 1"); p.wait("!!document.querySelector('#imp-file')", 30); r = p.ws.call("DOM.getDocument"); n = p.ws.call("DOM.querySelector", nodeId=r["result"]["root"]["nodeId"], selector="#imp-file")["result"]["nodeId"]
    p.ws.call("DOM.setFileInputFiles", files=[os.path.abspath(m)], nodeId=n); p.wait("window.planeImport.state().scr === 'A' && !window.planeImport.state().measuring", 60); p.wait("!!document.querySelector('[data-a=convert]')", 20)
def st(p, k): return p.js(f"const s = window.planeConvert.state(); return s && s.{k}")
def foto(p, f):
    import base64
    r = p.ws.call("Page.captureScreenshot", format="png"); open(f, "wb").write(base64.b64decode(r["result"]["data"]))

U, MODELO, QUE = sys.argv[2], sys.argv[3], (sys.argv[4] if len(sys.argv) > 4 else "todo").split(",")
CUENTA = """(() => { const W = window.Worker, L = window.__w = { live: 0, all: 0, gl: 0 }; window.Worker = class extends W { constructor(...a) { super(...a); this.__u = String(a[0]); L.live++; L.all++; } terminate() { if (!this.__d) { this.__d = 1; L.live--; } super.terminate(); } };
const g = HTMLCanvasElement.prototype.getContext; HTMLCanvasElement.prototype.getContext = function (k, ...a) { const c = g.call(this, k, ...a); if (c && /webgl/.test(k) && !c.__s) { c.__s = 1; L.gl++; const x = c.getExtension.bind(c); c.getExtension = (n) => { const e = x(n); if (e && n === 'WEBGL_lose_context' && !e.__p) { e.__p = 1; const f = e.loseContext.bind(e); e.loseContext = () => { L.gl--; f(); }; } return e; }; } return c; };
performance.setResourceTimingBufferSize(5000); window.__red = () => performance.getEntriesByType('resource').filter((e) => !/^(blob|data):/.test(e.name) && e.transferSize > 0).map((e) => e.name); window.__lag = 0; new PerformanceObserver((l) => l.getEntries().forEach((e) => { window.__lag = Math.max(window.__lag, e.duration); })).observe({ entryTypes: ['longtask'] }); })();"""
mal = 0
def ok(que, v, extra=""):
    global mal; mal += not v; print(("  bien  " if v else "  MAL   ") + que + (f"  [{extra}]" if extra != "" else ""), flush=True)
def nueva(w=1280, h=800, lang="es", tel=False):
    p = ui_cdp.Page("about:blank" if 0 else U + "/workshop", w, h, lang=lang, mobile=tel); p.ws.call("Page.addScriptToEvaluateOnNewDocument", source=CUENTA)
    if tel: p.ws.call("Emulation.setUserAgentOverride", userAgent="Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/126 Mobile Safari/537.36")
    p.goto(U + "/workshop?t=1"); p.errors.clear(); p.failed.clear(); return p
def fase(p, L, s=170):
    t = time.time(); p.wait(f"{json.dumps(L)}.includes(window.planeConvert.state()?.phase)", s); return time.time() - t
def convertir(p, m=None): subir(p, m or MODELO); time.sleep(.3); p.click("[data-a=convert]")
def abrir_ed(p, k): p.js(f"document.querySelector('[data-a=edit][data-v={k}]').scrollIntoView({{block:'center'}})"); time.sleep(.1); p.click(f"[data-a=edit][data-v={k}]"); time.sleep(.3)
def toca(p, sel): p.js(f"document.querySelector({json.dumps(sel)}).scrollIntoView({{block:'center'}})"); time.sleep(.1); p.click(sel)
def desliza(p, f, v): p.js(f"const i = document.querySelector('input[type=range][data-f=\"{f}\"]'); i.value = {v}; i.dispatchEvent(new Event('input', {{bubbles: true}})); i.dispatchEvent(new Event('change', {{bubbles: true}})); return 1")
def claves(p): return dict(st(p, "keys"))
def limpio(p, que): ok(que + ": consola y red limpias", not p.errors and not p.failed, str((p.errors + p.failed)[:3]) if p.errors or p.failed else "")

def hacer():
    p = nueva()
    try:
        subir(p, MODELO); time.sleep(1); red = p.js("return window.__red().length"); p.js("window.__lag = 0"); t = time.time(); p.click("[data-a=convert]"); fase(p, ["wait", "make", "done", "fail"], 60); print("  avión con cortes: %.1f s" % (time.time() - t)); lag = p.js("return window.__lag"); fase(p, ["done", "fail"]); print("  todo: %.1f s" % (time.time() - t))
        s = p.js("const s = window.planeConvert.state(); return {phase: s.phase, err: s.err, stage: s.stage, F: s.F, n: s.keys.length, props: s.props}"); ok("todas las piezas", s["phase"] == "done", s["err"]); ok("cada pieza sustituye a la piel", s["stage"]["real"] == s["n"] and not s["stage"]["stale"], s["stage"]); print("  F:", json.dumps(s["F"])[:400])
        ok("0 peticiones de red con el modelo abierto", p.js("return window.__red().length") == red, p.js(f"return window.__red().slice({red})")); ok("tareas largas", p.js("return window.__lag") < 100, f"{lag:.0f} y {p.js('return window.__lag'):.0f} ms")
        ok("un solo amarillo", p.js("return [...document.querySelectorAll('#conv button')].filter((b) => b.offsetParent && getComputedStyle(b).backgroundColor === 'rgb(255, 210, 31)').length") == 1); ok("sin ≈ al acabar", "≈" not in p.js("return document.querySelector('#cv-card').innerText")); ok("sin emojis", not re.search(r"[\U0001F000-\U0001FAFF\u2600-\u27BF]", p.js("return document.querySelector('#conv').innerText")))
        p.js("window.__zip = null; const q = URL.createObjectURL; URL.createObjectURL = (b) => { window.__zip = b.size; return q.call(URL, b); }"); p.click(".cv-dl"); p.wait("window.__zip > 0", 60); ok("baja el ZIP", True, p.js("return window.__zip")); limpio(p, "hacer")
    finally: p.close()
def cambios():
    p = nueva()
    try:
        convertir(p); fase(p, ["done", "fail"]); a = claves(p); g0 = st(p, "F")["g"]; abrir_ed(p, "ctl"); t = time.time(); desliza(p, "ail.to", 85); time.sleep(.3); p.wait("window.planeConvert.state().c.ail.to === 0.85 && ['wait','make'].includes(window.planeConvert.state().phase)", 20); print("  plano tras el cambio: %.1f s" % (time.time() - t)); b = claves(p); d = sorted(k for k in b if a.get(k) != b[k]); ok("alerón: sólo cambian piezas del ala", d and all(k.startswith("wing") or k.startswith("horn") for k in d), d); ok("sólo ésas se rayan", st(p, "stage")["stale"] <= len(d), st(p, "stage")["stale"]); fase(p, ["done", "fail"]); print("  rehecho: %.1f s" % (time.time() - t)); ok("acaba bien", st(p, "phase") == "done", st(p, "err"))
        t = time.time(); p.key("z", mods=2); p.wait("window.planeConvert.state().undo === 0 && window.planeConvert.state().phase === 'done'", 30); ok("Ctrl+Z: vuelve sin rehacer nada", claves(p) == a, "%.1f s" % (time.time() - t)); ok("y el peso de antes", abs(st(p, "F")["g"] - g0) < 1); p.key("y", mods=2); time.sleep(.3); p.wait("window.planeConvert.state().redo === 0 && window.planeConvert.state().phase === 'done'", 30); ok("Ctrl+Y: lo repite", claves(p) == b)
        for f in ("ail.on", "elev.on", "rud.on"): toca(p, f'[data-f="{f}"]'); time.sleep(.2)
        p.wait("['wait','make','done'].includes(window.planeConvert.state().phase) && !window.planeConvert.state().c.rud.on", 30); ok("sin mandos: no queda ninguno", not [k for k in claves(p) if re.search("aileron|elev|rudder|horn", k)]); ok("y se dice que así no vuela", st(p, "F")["level"] == "red" and "noelev" in st(p, "F")["why"], st(p, "F")["why"])
        for _ in range(3): p.click("[data-a=undo]"); time.sleep(.2)
        p.wait("window.planeConvert.state().phase === 'done'", 60); p.click("[data-a=edit][data-v='']"); abrir_ed(p, "motor"); toca(p, '[data-f="motor.kind"][data-v=\'"none"\']'); time.sleep(.3); p.wait("window.planeConvert.state().c.motor.kind === 'none' && window.planeConvert.state().phase !== 'plan'", 30); ok("sin motor: se quita de verdad", not st(p, "L")["motors"] and not st(p, "F")["tw"], st(p, "F")["why"]); foto(p, f"{CAP}/sinmotor.png"); p.click("[data-a=undo]")
        p.wait("window.planeConvert.state().phase === 'done'", 90); p.click("[data-a=edit][data-v='']"); abrir_ed(p, "cuts"); time.sleep(.4); c0 = st(p, "L")["cuts"]; r = p.js("const e = document.querySelector('.cv-k'); if (!e) return null; const b = e.getBoundingClientRect(); return [b.x + 22, b.y + 22]"); ok("hay tiradores sobre el avión", bool(r), p.js("return document.querySelectorAll('.cv-k').length"))
        if r: foto(p, f"{CAP}/cortes.png"); L0 = st(p, 'L'); iz = L0['cuts']['body'][0] - L0['limits']['body'][0][0] > 3; q = -1 if iz else 1; p.drag(r[0], r[1], r[0] + 30 * q, r[1] - 18 * q); time.sleep(.4); p.wait("window.planeConvert.state().phase !== 'plan'", 30); c1 = st(p, "L")["cuts"]; ok("arrastrar mueve un corte", c0 != c1, f"{c0['body']} → {c1['body']} · {c0['wing']} → {c1['wing']}"); toca(p, "[data-a=autocuts]"); time.sleep(.3); p.wait("window.planeConvert.state().phase !== 'plan'", 30); ok("Automático los devuelve", st(p, "L")["cuts"] == c0)
        limpio(p, "cambios")
    finally: p.close()
def cancelar():
    p = nueva()
    try:
        convertir(p); fase(p, ["make"], 60); p.wait("window.planeConvert.state().n >= 2 || window.planeConvert.state().phase !== 'make'", 90); t = p.js("const t = performance.now(); document.querySelector('[data-a=cancel]').click(); return performance.now() - t"); time.sleep(.2); w = p.js("return window.__w.live"); ok("cancelar para en el acto", st(p, "phase") == "idle" and t < 200, f"{t:.0f} ms, Workers vivos {w}"); n = st(p, "stage")["real"]; ok("y se quedan las hechas", n >= 2, n); ok("ofrece seguir", p.js("return !!document.querySelector('.cv-f [data-a=make]')")); foto(p, f"{CAP}/cancelado.png")
        p.click("[data-a=make]"); fase(p, ["done", "fail"]); ok("sigue y acaba", st(p, "phase") == "done", st(p, "err")); limpio(p, "cancelar")
        if p.js("return !!window.__conv"): p.js("window.__conv.fail = 'body_2'"); abrir_ed(p, "wall"); toca(p, '[data-f="wall"][data-v="1.2"]'); fase(p, ["fail"], 120); m = p.js("return document.querySelector('.cv-body .mal').innerText"); ok("una pieza mal: se dice cuál y no deja bajar", "cuerpo" in m and p.js("return document.querySelector('.cv-dl').getAttribute('aria-disabled')") == "true", m); foto(p, f"{CAP}/pieza_mal.png")
    finally: p.close()
def guardar():
    p = nueva()
    try:
        g0 = p.js("return window.__w.gl"); convertir(p); fase(p, ["wait", "make", "done"], 60); abrir_ed(p, "wall"); toca(p, '[data-f="mat"][data-v=\'"petg"\']'); time.sleep(1.6); ok("se guarda solo", st(p, "saved") is True and p.js("return localStorage.getItem('mech3d.conv')") == "1"); c = st(p, "C"); d = p.js("return JSON.stringify(window.plane.design())"); p.key("Escape"); ok("Esc cierra primero la hoja", st(p, "ed") is None and st(p, "open")); p.key("Escape"); time.sleep(.3); ok("y luego la ventana", not p.js("return !!window.planeConvert.state()")); ok("Workers y WebGL sueltos", p.js("return window.__w.live") <= 1 and p.js("return window.__w.gl") == g0, f'{g0} {p.js("return window.__w")}'); ok("el avión del taller sigue igual", p.js("return JSON.stringify(window.plane.design())") == d)
        p.goto(U + "/workshop?t=2"); time.sleep(1); p.click("#f-conv") if p.js("const b = document.querySelector('#m-btn, .menu .mbtn'); if (b) b.click(); const c = document.querySelector('#f-conv'); return !!(c && c.offsetWidth)") else ok("en el menú", False); fase(p, ["wait", "make", "done", "fail"], 90); ok("el menú la abre con lo elegido", st(p, "C") == c); foto(p, f"{CAP}/menu_abre.png"); p.click("#conv [data-a=close]"); time.sleep(.4); p.js("window.plane.gallery.open(); return 1"); time.sleep(.6); ok("en la galería: «Tu modelo convertido»", p.js("const b = document.querySelector('#gal-conv'); return b && b.innerText.trim()") == "Tu modelo convertido"); foto(p, f"{CAP}/galeria.png"); p.js("document.querySelector('#gal-conv').scrollIntoView({block:'center'})"); p.click("#gal-conv"); fase(p, ["wait", "make", "done", "fail"], 90); ok("vuelve con lo elegido", st(p, "C") == c); p.js("document.querySelector('[data-a=del]').scrollIntoView({block:'center'})"); p.click("[data-a=del]"); p.js("document.querySelector('[data-a=delyes]').scrollIntoView({block:'center'})"); p.click("[data-a=delyes]"); time.sleep(.5); ok("Borrar lo quita", not p.js("return !!window.planeConvert.state()") and not p.js("return !!document.querySelector('#gal-conv') || !!localStorage.getItem('mech3d.conv')")); limpio(p, "guardar")
    finally: p.close()
def fugas():
    p = nueva()
    try:
        convertir(p); fase(p, ["wait", "make", "done"], 60); time.sleep(.5); p.js("document.querySelector('#conv [data-a=close]').click()"); time.sleep(.4); a = p.js("return window.__w")
        for i in range(10): p.js("window.planeConvert.open(); return 1"); fase(p, ["wait", "make", "done"] if i % 3 else ["plan", "wait", "make"], 60); time.sleep(.2 * (i % 3)); p.js("document.querySelector('#conv [data-a=close]').click()"); time.sleep(.25)
        time.sleep(1); b = p.js("return window.__w"); ok("10 veces abrir y cerrar: nada vivo", b["live"] == a["live"] and b["gl"] == a["gl"], f"{a} → {b}"); limpio(p, "fugas")
    finally: p.close()
def teclado():
    p = nueva()
    try:
        convertir(p); fase(p, ["make", "done"], 60); ok("el foco entra en la ventana", p.js("return document.querySelector('#conv').contains(document.activeElement)")); seen = []
        for _ in range(40): p.key("Tab"); seen.append(p.js("const e = document.activeElement; return e.id || e.dataset.v || e.dataset.a || e.tagName"))
        ok("Tab llega a todo y no sale", {"cv-3d", "size", "cuts", "foam", "like"} <= set(seen) and p.js("return document.querySelector('#conv').contains(document.activeElement) || document.activeElement === document.body"), " ".join(map(str, seen[:24]))); p.js("document.querySelector('[data-a=edit][data-v=tube]').focus()"); p.key("Enter", text="\r"); time.sleep(.3); ok("Entrar abre y el foco va a la hoja", st(p, "ed") == "tube" and p.js("return document.activeElement.className") == "cv-bk"); p.key("Escape"); ok("Esc devuelve el foco a su línea", p.js("return document.activeElement.dataset.v") == "tube"); n = p.js("return [...document.querySelectorAll('#conv button, #conv input')].filter((e) => e.offsetParent && !(e.innerText || '').trim() && !e.getAttribute('aria-label') && !e.closest('label') && !e.id && !e.closest('[aria-hidden]')).map((e) => e.outerHTML.slice(0, 80))"); ok("todo botón tiene nombre", not n, n); limpio(p, "teclado")
    finally: p.close()
def anchos():
    for w, h, tel in ((360, 740, True), (390, 844, True), (768, 1024, True), (1280, 800, False)):
        for l in ("es", "en"):
            p = nueva(w, h, l, tel)
            try:
                convertir(p); fase(p, ["idle", "wait", "make", "done"], 90); time.sleep(.3); q = []
                for k in (None, "size", "motor", "batt", "tube", "ctl", "wall", "bed", "cuts", "gone"):
                    if k: abrir_ed(p, k)
                    r = p.js("const D = document.querySelector('#conv'), B = D.querySelector('.cv-body'), out = []; if (B.scrollWidth > B.clientWidth + 1 || D.scrollWidth > innerWidth) out.push('se sale'); for (const e of D.querySelectorAll('button,input')) { if (!e.offsetParent || e.closest('[aria-hidden]')) continue; const r = e.getBoundingClientRect(); if (r.width && (r.left < -1 || r.right > innerWidth + 1)) out.push('fuera ' + e.outerHTML.slice(0, 60)); if (e.scrollWidth > e.clientWidth + 2 && e.type !== 'range') out.push('cortado ' + e.innerText); if (matchMedia('(pointer:coarse)').matches && r.height < 43.5) out.push('bajo ' + Math.round(r.height) + ' ' + e.outerHTML.slice(0, 70)); } const v = D.querySelector('#cv-3d').clientHeight / innerHeight; if (innerWidth <= 820 && v < 0.445) out.push('vista ' + v.toFixed(2)); return out"); q += [f"{k}: {x}" for x in r]
                    if w in (360, 768) and l == "es" and k in (None, "ctl", "motor"): foto(p, f"{CAP}/a{w}_{k or 'lista'}.png")
                    if k: p.click("[data-a=edit][data-v='']")
                ok(f"{w} px {l}", not q, q[:5]); limpio(p, f"{w} {l}")
            finally: p.close()
def salidas():
    p = nueva()
    try:
        convertir(p); fase(p, ["wait", "make", "done"], 60); toca(p, ".cv-out [data-a=like]"); p.wait("window.planeImport.state().scr === 'B' && window.planeImport.state().res", 90); r = p.js("const s = window.planeImport.state(); return [s.span, s.res.like]"); ok("«Hacer uno parecido» abre la comparación", True, r); foto(p, f"{CAP}/parecido.png"); p.js("document.querySelector('#imp [data-a=close]').click()"); time.sleep(.4); p.js("window.planeConvert.open(); return 1"); fase(p, ["wait", "make", "done"], 90); toca(p, "[data-a=foam]"); p.wait("!window.planeConvert.state() && window.planeImport.guide()", 60); time.sleep(1); g = p.js("return window.planeImport.guide()"); ok("foamboard o balsa: carga el gemelo con la guía encima", g["on"] and g["visible"], g); ok("con su envergadura", abs(p.js("return +window.plane.design().wing.span") - g["span"]) < 2); foto(p, f"{CAP}/gemelo.png"); limpio(p, "salidas")
    finally: p.close()
def telefono():
    p = nueva(390, 844, "es", True)
    try:
        convertir(p); fase(p, ["idle"], 90); ok("no hace piezas solo", st(p, "stage")["real"] == 0 and st(p, "small")); p.js("window.__zip = null; const q = URL.createObjectURL; URL.createObjectURL = (b) => { window.__zip = b.size; return q.call(URL, b); }"); p.click(".cv-dl"); time.sleep(.2); foto(p, f"{CAP}/tel_aviso.png"); ok("avisa de que tarda", "varios minutos" in p.js("return document.querySelector('.cv-f').innerText")); t = time.time(); p.click("[data-a=dlgo]"); time.sleep(2); foto(p, f"{CAP}/tel_haciendo.png"); p.wait("window.__zip > 0 || window.planeConvert.state().phase === 'fail'", 170); ok("hace el ZIP", p.js("return window.__zip > 0"), f"{time.time() - t:.0f} s, {p.js('return window.__zip')} bytes, {st(p, 'err')}"); ok("sin guardar mallas", st(p, "stage")["real"] == 0); toca(p, "[data-a=edit][data-v=wall]"); ok("0,6 sólo en PC", p.js("return document.querySelector('[data-f=wall][data-v=\"0.6\"]').getAttribute('aria-disabled')") == "true"); limpio(p, "teléfono")
    finally: p.close()
def no():
    for m, frase in ((os.path.join(os.path.dirname(MODELO), "no_laminas.stl"), "no tienen grosor"), (os.path.join(os.path.dirname(MODELO), "no_ala_volante.stl"), "ala volante")):
        p = nueva()
        try: subir(p, m); time.sleep(.6); ok(f"{m}: no se ofrece y dice por qué", p.js("return document.querySelector('[data-a=convert]').hidden") and frase in p.js("return document.querySelector('#cv-no').innerText"), p.js("return document.querySelector('#cv-no').innerText")); ok("el amarillo vuelve a «Hacer uno parecido»", p.js("return document.querySelector('[data-a=like]').classList.contains('go')")); foto(p, f"{CAP}/{os.path.basename(m)}.png"); limpio(p, m)
        finally: p.close()
CAP = os.path.abspath(sys.argv[5]) if len(sys.argv) > 5 else tempfile.mkdtemp(prefix="conv-capturas-"); os.makedirs(CAP, exist_ok=True); T0 = [hacer, cambios, cancelar, guardar, fugas, teclado, salidas, telefono, no, anchos]
for f in (T0 if __name__ == "__main__" else []):
    if QUE == ["todo"] or f.__name__ in QUE:
        print(f.__name__, flush=True); t = time.time()
        try: f()
        except Exception as e: ok(f.__name__ + " no terminó", False, "".join(traceback.format_exception_only(type(e), e)).strip()[:300] + " · línea " + str(e.__traceback__.tb_next.tb_lineno if e.__traceback__.tb_next else "?"))
        print("  (%.0f s)" % (time.time() - t), flush=True)
if __name__ == "__main__": print("MAL:", mal); sys.exit(1 if mal else 0)
