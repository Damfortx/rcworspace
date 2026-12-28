"""El equipo a la vista (equipo3d.js) con ratón, dedo y teclado de verdad. Partes de un minuto, un Chrome cada una:
python docs/avion/tests/equipo/test_equipo_ui.py http://127.0.0.1:PUERTO/workshop pc|movil|avanzado|radio|cambios|balsa|foam|ingles|perf|memoria|justo [--fotos CARPETA]"""
import json, os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from ui_cdp import Page

U, PARTE = sys.argv[1], sys.argv[2]
FOTOS = sys.argv[sys.argv.index("--fotos") + 1] if "--fotos" in sys.argv else ""
LISTO = "window.plane.equipo && window.plane.equipo.state().estado"
bien = mal = 0


def ok(que, v, dato=""):
    global bien, mal
    bien += bool(v); mal += not v
    print(("  bien  " if v else "  MAL   ") + que + (f"  [{dato}]" if dato != "" else ""), flush=True)


class P(Page):
    def st(self): return self.js("return window.plane.equipo.state()")
    def lab(self): return self.js("return window.plane.design().balanceLab || null")
    def px(self, k): return self.js(f"return window.plane.equipo._px({json.dumps(k)})")
    def foto(self, n):
        if FOTOS: self.shot(os.path.join(FOTOS, n + ".png"))
    def cierra(self): self.js("document.querySelectorAll('dialog[open]').forEach((x) => x.close())"); time.sleep(.25)
    def tipo(self, t, span=0, m=""):
        self.js(f"await window.plane.chooseType({json.dumps(t)}{',' + str(span) if span else ''})"); self.settle(700)
        if m: self.js(f"document.querySelector('#fab-sel [data-fab={m}]').click()"); time.sleep(.5); self.settle(500)
        self.wait(LISTO, 60); time.sleep(.5); self.cierra()
    def espera(self, cond, t=8): return self.wait(f"((s) => {cond})(window.plane.equipo.state())", t)
    def toques(self, tipo, pts): self.ws.call("Input.dispatchTouchEvent", type=tipo, touchPoints=[{"x": a, "y": b, "id": i} for i, (a, b) in enumerate(pts)])


def abre(w=1440, h=860, ui="simple", movil=False, lang="es"):
    p = P(U, w, h, ui=ui, mobile=movil, lang=lang); p.wait(LISTO, 40); p.js("await window.plane.chooseType('trainer')"); p.settle(700)
    for _ in range(6): p.cierra()
    p.goto(U); p.wait(LISTO, 40); time.sleep(.8); p.cierra(); return p


def pc(p):
    s = p.st(); ok("al abrir, sin tocar nada: se ve", s["visible"] and s["n"] == 4 and s["open"], s["estado"]); ok("nada guardado", p.lab() is None); p.foto("pc")
    b = p.px("bat"); p.drag(*b, b[0] + 90, b[1] - 45, 12); time.sleep(.6); s2 = p.st()
    ok("arrastrar la batería mueve el CG", s2["x"] > s["x"] + 50 and s2["cg"] > s["cg"] + 5, f'{s["x"]}->{s2["x"]}'); ok("dice que cae de cola, en rojo", s2["estado"][0] == "atras", s2["estado"]); ok("se guarda", abs(p.lab()["battery"]["x"] - s2["x"]) < .06, p.lab()); p.foto("pc_atras")
    ok("quien no ve se entera al soltar", "Cae de cola" in p.js("return [...document.querySelectorAll('p.vh[role=status]')].map((e) => e.textContent).join('|')"))
    p.click("#equipo .eq-ok"); time.sleep(.6); ok("«Ponerla ahí»", abs(p.st()["x"] - s["best"]) < .1 and not (p.lab() or {}).get("battery"), p.lab())
    p.js("window.plane.undo()"); time.sleep(.8); ok("deshacer la devuelve", abs(p.st()["x"] - s2["x"]) < .1, p.st()["x"]); p.js("window.plane.undo()"); time.sleep(.8); ok("deshacer otra vez: como al principio", p.lab() is None and abs(p.st()["x"] - s["x"]) < .1)
    q = p.px("sv"); p.drag(*q, q[0] + 60, q[1] - 30, 12); time.sleep(.6); s3 = p.st(); ok("los servos se corren", s3["sx"] > s["sx"] + 20 and s3["que"] == "sv", f'{s["sx"]}->{s3["sx"]}'); p.foto("pc_servos"); p.click("#equipo .eq-ok"); time.sleep(.6); ok("y vuelven", p.lab() is None, p.lab())
    p.click("#equipo [data-q=bat]"); time.sleep(.2); p.js("document.querySelector('#equipo input[type=range]').focus()"); a = p.st()["x"]
    for _ in range(3): p.key("ArrowRight")
    time.sleep(.9); ok("flechas: 5 mm cada una", abs(p.st()["x"] - a - 15) < .2, p.st()["x"] - a); ok("el teclado no pierde el sitio al guardar", p.js("return document.activeElement.type") == "range"); ok("se dice cuánto", "mm hacia el morro" in p.js("return document.activeElement.getAttribute('aria-valuetext')"))
    p.js("window.plane.undo()"); time.sleep(.7); f = p.px(0); p.click_xy(*f); time.sleep(.4); ok("servo del ala: dice dónde se mueve", "Se mueven en «Servos»" in p.st()["aviso"]); p.foto("pc_fijo"); p.click("#equipo [data-sv]"); time.sleep(1); ok("y abre «Servos»", p.js("return window.plane.radio.state().open")); ok("con «Servos» abierto se calla", not p.st()["visible"]); p.js("window.plane.radio.close()"); time.sleep(.6); ok("al salir vuelve", p.st()["visible"])
    if p.js("return !!document.querySelector('#equipo [data-alt]')"):
        p.click("#equipo [data-alt]"); time.sleep(.8); ok("«Probar» la otra batería: sin plomo", p.st()["estado"][0] == "ok" and p.st()["alt"], p.st()["estado"]); p.foto("pc_otra"); p.click("#equipo [data-alt]"); time.sleep(.8); ok("«Volver»", p.lab() is None, p.lab())
    p.click("#s-view [data-s=apart], [data-s=apart]") if p.js("return !!document.querySelector('[data-s=apart]')") else p.js("window.plane.explode(true)"); time.sleep(.9); ok("con las piezas separadas se calla", not p.st()["visible"]); p.js("window.plane.explode() && document.querySelector('[data-s=apart]').click()"); time.sleep(1); ok("y vuelve", p.st()["visible"])
    p.click("#equipo .eq-h"); time.sleep(.3); ok("se pliega", not p.st()["open"]); p.goto(U); p.wait(LISTO, 40); time.sleep(.5); ok("y se recuerda plegada", not p.st()["open"])


def movil(p):
    s = p.st(); ok("pastilla cerrada", not s["open"] and s["visible"], s["estado"]); p.foto("movil"); r = p.js("const r = document.querySelector('#equipo').getBoundingClientRect(), v = document.querySelector('#view').getBoundingClientRect(); return [r.width, r.height, r.bottom <= v.bottom, r.right < innerWidth]"); ok("cabe y mide 44 px", r[1] >= 44 and r[2] and r[3], r)
    b = p.px("bat"); p.touch_drag(b[0] + 9, b[1] + 9, b[0] + 9, b[1] + 9, 1); time.sleep(.5); ok("un toque la abre y no la mueve", p.st()["open"] and p.st()["x"] == s["x"] and p.lab() is None); p.foto("movil_hoja")
    chico = p.js("return [...document.querySelectorAll('#equipo button,#equipo input')].filter((e) => e.getClientRects().length && e.getBoundingClientRect().height < 44).map((e) => e.className || e.textContent)"); ok("todo ≥ 44 px", not chico, chico); ok("la hoja no tapa el avión", p.js("return document.querySelector('#equipo').getBoundingClientRect().top >= document.querySelector('#view').getBoundingClientRect().bottom - 1"))
    b = p.px("bat"); p.touch_drag(*b, b[0] + 50, b[1] - 22, 10); time.sleep(.7); s2 = p.st(); ok("con un dedo se mueve", s2["x"] > s["x"] + 40, s2["x"]); p.foto("movil_atras")
    b = p.px("bat"); cam = "return window.plane.equipo._cam()"; c0 = p.js(cam); p.toques("touchStart", [b])
    for k in range(1, 6): p.toques("touchMove", [(b[0] - 6 * k, b[1] + 3 * k)])
    m = p.st()["x"]; p.toques("touchStart", [(b[0] - 30, b[1] + 15), (b[0] + 60, b[1] + 70)])
    for k in range(1, 9): p.toques("touchMove", [(b[0] - 30 - 5 * k, b[1] + 15 - 4 * k), (b[0] + 60 + 6 * k, b[1] + 70 + 5 * k)]); time.sleep(.02)
    p.toques("touchEnd", []); time.sleep(.5); c1 = p.js(cam); ok("dos dedos: la batería vuelve a donde estaba", abs(p.st()["x"] - s2["x"]) < .1 and abs(m - s2["x"]) > 3, (m, p.st()["x"])); ok("y mueven la cámara", sum(abs(a - b) for a, b in zip(c0, c1)) > 20)
    c0 = p.js(cam); p.touch_drag(330, 185, 260, 215, 8); time.sleep(.5); ok("fuera de la batería, un dedo gira el avión", sum(abs(a - b) for a, b in zip(c0, p.js(cam))) > 20 and abs(p.st()["x"] - s2["x"]) < .1)
    p.click("#equipo .eq-h"); time.sleep(.3); ok("se cierra", not p.st()["open"])


def avanzado(p):
    s = p.st(); ok("Avanzado: a la vista y plegada", s["visible"] and not s["open"], s["estado"]); p.foto("avanzado"); PISA = "const r = document.querySelector('#equipo').getBoundingClientRect(); return [...document.querySelectorAll('#view button')].filter((e) => !e.closest('#equipo') && e.getClientRects().length).filter((e) => { const q = e.getBoundingClientRect(); return q.left < r.right && q.right > r.left && q.top < r.bottom && q.bottom > r.top; }).map((e) => e.id || e.textContent)"
    for w in (1440, 1100, 900): p.size(w, 760); time.sleep(.9); o = p.js(PISA); ok(f"no pisa ningún botón a {w} px", not o, o)
    p.size(1440, 860); time.sleep(.8)
    b = p.px("bat"); p.drag(*b, b[0] + 60, b[1] - 30, 10); time.sleep(.6); ok("se arrastra aunque haya una pieza debajo", p.st()["x"] > s["x"] + 20 and not p.js("return document.querySelector('#view').classList.contains('exploring')"), p.st()["x"]); p.js("window.plane.undo()"); time.sleep(.7)
    q = p.px(0); p.click_xy(q[0] + 45, q[1] + 28); time.sleep(.4); ok("y tocar el ala sigue abriendo la pieza", p.js("return document.querySelector('#view').classList.contains('exploring')")); p.key("Escape"); time.sleep(.3)
    p.click("#v-marks"); time.sleep(.4); ok("el botón de marcas lo apaga", not p.st()["visible"]); p.foto("avanzado_sin"); p.click("#v-marks"); time.sleep(.4); ok("y lo enciende", p.st()["visible"])
    p.click("#v-cut"); time.sleep(.5); ok("al cortar se calla y deja ver el aviso", not p.st()["visible"]); p.click("#cut-exit"); time.sleep(.5); ok("y vuelve", p.st()["visible"])
    p.click("#v-legend"); time.sleep(.5); t = p.js("return document.querySelector('#h-leyenda').textContent"); ok("la leyenda habla de lo que se ve", "Batería" in t and "Servos" in t and ("Zona buena del CG" in t or "Cada color" in t)); p.foto("avanzado_leyenda"); p.cierra()
    p.click("#inspect-tabs [data-ins=equilibrio]"); time.sleep(.6); p.js("const r = document.querySelector('#balance-lab .lab-bat input[type=range]'); r.value = 160; r.dispatchEvent(new Event('input', { bubbles: true })); r.dispatchEvent(new Event('change', { bubbles: true }));"); time.sleep(.7); s = p.st()
    ok("mover la batería en «Equilibrio» la mueve en el avión", abs(s["x"] - 160) < 1, s["x"]); cg = p.js("return parseFloat(document.querySelector('.lab-read strong').textContent)"); ok("los dos dicen el mismo CG", abs(cg - s["cg"]) < .11, (cg, round(s["cg"], 2))); p.foto("avanzado_equilibrio")
    p.js("const r = document.querySelector('#balance-lab [data-row=motor][name=g]'); r.value = 160; r.dispatchEvent(new Event('input', { bubbles: true })); r.dispatchEvent(new Event('change', { bubbles: true }));"); time.sleep(.7); s = p.st(); cg = p.js("return parseFloat(document.querySelector('.lab-read strong').textContent)"); ok("con pesos puestos a mano, también", abs(cg - s["cg"]) < .11, (cg, round(s["cg"], 2)))
    b = p.px("bat"); p.drag(*b, b[0] - 50, b[1] + 25, 10); time.sleep(.7); s2 = p.st(); cg = p.js("return parseFloat(document.querySelector('.lab-read strong').textContent)"); ok("y al arrastrarla en el avión, «Equilibrio» sigue", s2["x"] < s["x"] - 10 and abs(cg - s2["cg"]) < .11, (cg, round(s2["cg"], 2)))


def radio(p):
    s = p.st(); p.js("await window.plane.radio.auto(); await window.plane.radio.settled(); window.plane.radio.close();"); p.espera("s.radio", 20); time.sleep(2.5); s = p.st(); ok("servos puestos en «Servos»: se dibujan los suyos y no se corren", s["radio"] and s["n"] == 4 and not s["TS"], s["n"])
    d = p.js("const c = window.plane.radio.check(), S = window.plane.equipo.servos(); return Math.max(...c.servos.map((s) => { const q = S.find((x) => x.id === s.id); return q ? Math.hypot(...['x', 'y', 'z'].map((k) => q[k] - s.pos[k])) : 999; }))"); ok("en el mismo sitio que en «Servos»", d < .01, d); p.foto("radio")
    q = p.px(0); p.click_xy(*q); time.sleep(.4); ok("al tocarlos, el aviso", "Servos" in p.st()["aviso"]); p.goto(U); p.wait(LISTO, 40); time.sleep(3.5); ok("tras recargar, igual", p.st()["radio"] and p.st()["n"] == 4)


def cambios(p):
    b = p.px("bat"); p.drag(*b, b[0] + 90, b[1] - 45, 8); time.sleep(.6); ok("movida", p.lab() and p.lab().get("de"), p.lab()); p.js("window.plane.set('wing.root_chord', 230)"); p.settle(700); time.sleep(.6); s = p.st(); ok("cambia el ala: vuelve a su sitio", abs(s["x"] - s["best"]) < .1 and not (p.lab() or {}).get("battery"), p.lab()); ok("y se avisa", "volvió a su sitio" in p.js("return document.querySelector('#toasts').textContent")); p.foto("cambio")
    p.tipo("trainer"); TAM = lambda v: (p.js(f"const r = document.querySelector('#s-span'); r.value = {v}; r.dispatchEvent(new Event('input', {{ bubbles: true }})); r.dispatchEvent(new Event('change', {{ bubbles: true }}));"), p.settle(900), time.sleep(.7)); VE = lambda: p.js("const d = window.plane.design(); return [d.wing.span, ((d.balanceLab || {}).battery || {}).x || null]")
    p.js("window.plane.equipo.mueve(200, true)"); time.sleep(.7); TAM(1300); ok("movida y luego otro tamaño: vuelve a su sitio", VE() == [1300, None], VE())
    p.js("window.plane.undo()"); p.settle(700); time.sleep(.7); ok("deshacer: el tamaño de antes, con la batería donde la dejaste", VE() == [1000, 200], VE()); p.js("window.plane.undo()"); p.settle(500); time.sleep(.5); ok("deshacer otra vez: todo como al principio", VE() == [1000, None], VE())
    p.js("window.plane.redo()"); time.sleep(.6); p.js("window.plane.redo()"); p.settle(700); time.sleep(.6); ok("y rehacer", VE() == [1300, None], VE())
    for t in ("biplane", "jet_edf", "fw_zagi", "twin", "airliner"): p.tipo(t); s = p.st(); ok(t, s["estado"] and s["visible"] and abs(s["x"] - s["best"]) < .1 and p.lab() is None, s["estado"])
    p.js("window.plane.set('name', 'Otro')"); time.sleep(.5); ok("la cámara no queda con el ratón de arrastrar", not p.js("return document.querySelector('#view').classList.contains('eq-drag')"))


def balsa(p):
    for t in ("trainer", "sport", "bush", "glider", "biplane"):
        p.tipo(t); si = p.js("return window.plane.balsa.support().ok"); ok(t + " sale en balsa", si)
        if not si: continue
        p.js("document.querySelector('#fab-sel [data-fab=balsa]').click()"); time.sleep(.5); p.settle(500); p.wait("window.plane.method() === 'balsa' && " + LISTO, 25); p.cierra(); time.sleep(.6); s = p.st(); ok(t, s["estado"] and s["visible"] and not s["TS"], (s["estado"], s["n"])); p.foto("balsa_" + t)
    q = p.px(0); p.click_xy(*q); time.sleep(.4); ok("servo tocado: va en el hueco de su plano", "En balsa" in p.st()["aviso"] and not p.js("return !!document.querySelector('#equipo [data-sv]')"), p.st()["aviso"])


def foam(p):
    p.tipo("trainer", 0, "foamboard"); s = p.st(); ok("foamboard", s["estado"], s["estado"]); p.js("window.__n = 0; const f = window.fetch; window.fetch = (...a) => { if (/plane\\/foam/.test(String(a[0].url || a[0]))) window.__n++; return f(...a); };")
    b = p.px("bat"); p.drag(*b, b[0] - 60, b[1] + 30, 10); time.sleep(2.5); s2 = p.st(); ok("se mueve", s2["x"] < s["x"] - 10, s2["x"]); ok("no se atraviesan", s2["TS"] == [] or abs(s2["x"] - s2["sx"]) > 40, (s2["x"], s2["sx"])); ok("los planos no se rehacen", p.js("return window.__n") == 0, p.js("return window.__n")); p.foto("foam")


def ingles(p):
    p.foto("ingles"); b = p.px("bat"); p.drag(*b, b[0] + 90, b[1] - 45, 8); time.sleep(.6); t = p.js("return document.querySelector('#equipo').innerText.replace(/\\n+/g, ' / ')"); ok("balanza en inglés", "Tail-heavy" in t and "too far back" in t, t); q = p.px(0); p.click_xy(*q); time.sleep(.4); p.foto("ingles_atras")
    m = p.js("return Object.keys(window.i18n.misses ? window.i18n.misses() : {})"); m = [x for x in (m if isinstance(m, list) else [])]; ok("nada sin traducir", not m, m[:6])
    v = p.js("return i18n.t(document.querySelector('p.vh[role=status]') ? [...document.querySelectorAll('p.vh[role=status]')].pop().textContent : '')"); ok("lo que oye quien no ve, también", "servos" in v.lower() and "mueven" not in v, v)


def perf(p):
    p.ws.call("Emulation.setCPUThrottlingRate", rate=4); time.sleep(1)
    r = p.js("""const E = window.plane.equipo, v = E._view(), med = (a) => a.sort((x, y) => x - y)[a.length >> 1], p95 = (a) => a[Math.floor(a.length * .95)], R = {};
      const T = (n, f) => { const o = []; for (let i = 0; i < n; i++) { const t = performance.now(); f(i); o.push(performance.now() - t); } const m = med(o); return [m, p95(o)].map((q) => +q.toFixed(2)); };
      const s = E.state(); R.mover = T(60, (i) => E.mueve(s.best + 5 + i, false)); R.servos = s.TS.length ? T(60, (i) => E.mueve(s.s0 + i, false, 'sv')) : null; R.rehacer = T(30, () => E.build());
      const cuadro = () => { v.renderer.render(v.scene, v.camera); const g = v.renderer.getContext(); g.readPixels(0, 0, 1, 1, g.RGBA, g.UNSIGNED_BYTE, new Uint8Array(4)); };
      const con = [], sin = []; for (let k = 0; k < 6; k++) { E._G.visible = true; con.push(T(25, cuadro)[0]); R.dibujosCon = v.renderer.info.render.calls; E._G.visible = false; sin.push(T(25, cuadro)[0]); R.dibujosSin = v.renderer.info.render.calls; } E._G.visible = true; R.con = med(con); R.sin = med(sin); return R;"""); print("  ", r)
    ok("mover ≤ 4 ms", r["mover"][0] <= 4, r["mover"]); ok("rehacer ≤ 25 ms", r["rehacer"][0] <= 25, r["rehacer"]); ok("dibujos de más ≤ 20", r["dibujosCon"] - r["dibujosSin"] <= 20, r["dibujosCon"] - r["dibujosSin"]); ok("fotograma ≤ +2 ms", r["con"] - r["sin"] <= 2, round(r["con"] - r["sin"], 2))


def memoria(p):
    r = p.js("const E = window.plane.equipo, v = E._view(), m = () => ({ ...v.renderer.info.memory }), f = () => new Promise((r) => { v.req(); setTimeout(r, 60); }); for (let i = 0; i < 3; i++) { E.build(); await f(); } const a = m(); for (let i = 0; i < 40; i++) { E.build(); E.mueve(E.state().best + i, false); if (E.state().TS.length) E.mueve(E.state().s0 + i, false, 'sv'); await f(); } E.build(); await f(); return [a, m()]"); ok("40 rehechos: ni una geometría ni textura más", r[0] == r[1], r)


def justo(p):
    """teléfono: nada tapa nada; «Servos» devuelve la imagen a su sitio; y si la batería no cabe, se dice"""
    CAJA = "const r = (q) => document.querySelector(q).getBoundingClientRect(), E = r('#equipo'), pisa = (a, b) => a.left < b.right && a.right > b.left && a.top < b.bottom && a.bottom > b.top, en = ([x, y]) => x > E.left && x < E.right && y > E.top && y < E.bottom;"
    VISTA = "const v = window.plane.equipo._view().camera.view; return v && v.enabled ? [v.offsetX, v.offsetY, v.fullWidth].map(Math.round) : null"
    for t in ("trainer", "aero3d", "jet_edf", "fw_zagi"): p.tipo(t); ok(t + ": la pastilla no tapa ni la batería ni su letrero", not p.js(CAJA + "return en(window.plane.equipo._px('bat')) || pisa(r('.eq-l.bat'), E)")); 
    p.tipo("trainer"); v0 = p.js(VISTA); ok("la imagen deja sitio a la pastilla", v0, v0); p.js("window.plane.radio.open('place')"); time.sleep(1.5); p.js("window.plane.radio.close()"); time.sleep(1); ok("tras «Servos», igual que antes", p.js(VISTA) == v0 and p.st()["visible"], p.js(VISTA))
    p.js("window.plane.equipo.mueve(200, true)"); time.sleep(.6); ok("«Va aquí» en vez de «Batería», y a la vista", p.js(CAJA + "const s = (q) => document.querySelector(q).getClientRects().length; return s('.eq-l.eq-k') && !s('.eq-l.bat') && !pisa(r('.eq-l.eq-k'), E)")); p.js("window.plane.undo()"); time.sleep(.7)
    p.js("window.plane.set('fuselage.width', 25); window.plane.set('fuselage.height', 28)"); p.settle(900); time.sleep(.6); s = p.st(); c = p.js("return window.plane.balance().cabe"); ok("si no cabe, lo dice", c is False and s["estado"][1] == "No cabe la batería", (c, s["estado"])); p.foto("no_cabe"); p.js("window.plane.undo()"); time.sleep(.8)
    p.js("document.querySelector('#ui-sw [data-ui=full], #ui-sw button:last-child').click()"); time.sleep(1); p.cierra(); p.js("document.querySelector('#fab-sel [data-fab=foamboard]').click()"); p.wait("window.plane.method() === 'foamboard' && " + LISTO, 25); time.sleep(1.5); p.wait(LISTO, 40); time.sleep(.5); p.cierra(); p.js("document.querySelector('.howbox .x').click()"); time.sleep(.4)
    ok("Avanzado, foamboard: no se encima con «Trazar» y «Armar»", not p.js(CAJA + "return ['#trace-open', '#fold-open'].some((q) => pisa(r(q), E)) || en(window.plane.equipo._px('bat'))")); p.foto("movil_foam")


ANCHO = {"justo": dict(w=390, h=844, movil=True), "movil": dict(w=390, h=844, movil=True), "perf": dict(w=390, h=844, movil=True), "avanzado": dict(ui="full"), "ingles": dict(lang="en")}
p = abre(**ANCHO.get(PARTE, {}))
try:
    globals()[PARTE](p); p.pump(); ok("sin errores en la página", not p.errors and not p.failed, (p.errors + p.failed)[:3])
finally:
    p.close()
print(f"{PARTE}: {bien} bien, {mal} mal"); sys.exit(1 if mal else 0)
