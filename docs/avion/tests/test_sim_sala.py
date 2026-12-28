"""Simulador, volar con amigos: lo que ve la persona (sim_sala.js, sim_ui.js, sim.js). Con el navegador de verdad (ui_cdp.py) y el servidor público en marcha.
  python docs/avion/tests/test_sim_sala.py URL [carpeta de capturas]        QUE=sin,crear,llega,encima_sim,encima_sala,sitios,estados,vuela,telefono,verdad
Casi todo va con una conexión de mentira (se cambia sim_red.js al bajarlo), para poder provocar sala llena, cortes y entradas; «verdad» usa el servidor y dos navegadores."""
import base64, json, os, sys, time
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ui_cdp import Page

B, FOTOS = sys.argv[1].rstrip("/") + "/workshop", sys.argv[2] if len(sys.argv) > 2 else None
E, F, COD = "window.simulador.ui.estado()", "window.__F", "K7M2P9QX"
mal, n = [], 0
RED = """export const BANDERAS = { vuela: 1, mano: 2, roto: 4, pausa: 8, tren: 16 };
export function red(o) { const F = window.__F ||= { caso: 'dentro', yo: 0, n: 0, aviones: [], nombres: [], cerradas: 0, L: [] }; try { Object.assign(F, JSON.parse(sessionStorage.__caso || '{}')); } catch (e) {}
  const r = { estado: 'conectando', motivo: '', sala: o.sala, yo: null, otros: new Map(), envia(E, m, b) { F.n++; F.ult = { E, m, b }; }, cambiaAvion(d) { F.aviones.push(d.name); }, cambiaNombre(s) { F.nombres.push(s); }, muestra: () => (r.estado === 'dentro' ? F.L : []), cierra() { F.cerradas++; r.estado = 'fuera'; } };
  F.r = r; F.o = o; F.veces = (F.veces || 0) + 1; F.di = (e, x = {}) => { Object.assign(r, x); r.estado = e; o.alCambiar(r, { t: 'estado' }); };
  F.entra = (id, nombre, avion = o.avion) => { r.otros.set(id, { id, nombre, avion }); F.L.push({ id, pos: [-20 + 4 * id, 3 * id, -0.3], q: [1, 0, 0, 0], vel: [0, 0, 0], mandos: { ail: 0, ele: 0, rud: 0, flap: 0 }, gas: 0.5, banderas: 1, viejo: false }); o.alCambiar(r, { t: 'entra', id }); };
  F.sale = (id) => { r.otros.delete(id); F.L = F.L.filter((x) => x.id !== id); o.alCambiar(r, { t: 'sale', id }); };
  setTimeout(() => { if (r.estado !== 'conectando') return; if (F.caso === 'dentro') F.di('dentro', { sala: o.sala || '""" + COD + """', yo: F.yo }); else if (F.caso !== 'espera') F.di(F.caso); }, 120); return r; }"""


def di(ok, que, x=""):
    global n
    n += 1
    if not ok: mal.append(que)
    print(("bien  " if ok else "MAL   ") + que + (f"  · {x}" if x not in ("", None) else ""), flush=True)


class P(Page):
    def __init__(self, url, w=1366, h=768, red=True, antes="", girar=True, **k): self._u, self._red, self._antes, self._asi = url, red, antes, girar; super().__init__("about:blank", w, h, **k)
    def goto(self, url):
        if url == "about:blank":
            self.ws.call("Page.addScriptToEvaluateOnNewDocument", source="navigator.getGamepads = () => []; " + ("try { const o = JSON.parse(localStorage['mech3d.sim'] || '{}'); if (!('asi' in o)) { o.asi = 1; localStorage['mech3d.sim'] = JSON.stringify(o); } } catch (e) {}" if self._asi else "") + self._antes)
            if self._red: self.ws.call("Fetch.enable", patterns=[{"urlPattern": "*sim_red.js*"}])
            url = self._u
        return super().goto(url)
    def pump(self):
        for e in list(self.ws.events):
            if e["method"] == "Fetch.requestPaused":
                self.ws.events.remove(e); self.ws.call("Fetch.fulfillRequest", requestId=e["params"]["requestId"], responseCode=200, responseHeaders=[{"name": "Content-Type", "value": "text/javascript"}], body=base64.b64encode(RED.encode()).decode())
        super().pump()
    def js(self, code, raise_=True):
        if self._red and "await new Promise" in code: time.sleep(0)
        return super().js(code, raise_)
    def fase(self, f, t=90): return self.wait(f"window.simulador && window.simulador.ui && {E} && {E}.f === '{f}'", t)
    def en(self, e="dentro", t=20): return self.wait(f"window.simulador && window.simulador.ui && {E} && {E}.sala && {E}.sala.estado === '{e}'", t)
    def fila(self): return self.js("const e = document.querySelector('#sim .sl-fila'); return e ? { t: e.querySelector('b').innerText, s: e.querySelector('div > span').innerText, b: [...e.querySelectorAll('button')].map((x) => x.innerText.trim()) } : null")
    def salidas(self): return self.js(f"const o = {{}}; for (const b of document.querySelectorAll('#sim [data-seg=empezar] button')) {{ b.click(); o[b.dataset.v] = {E}.E.pos.slice(0, 2).map((x) => Math.round(x * 100) / 100 + 0); }} return o")
    def hash(self): return self.js("return location.hash")
    def foto(self, x):
        if FOTOS: os.makedirs(FOTOS, exist_ok=True); r = self.ws.call("Page.captureScreenshot", format="jpeg", quality=74); open(os.path.join(FOTOS, x + ".jpg"), "wb").write(base64.b64decode(r["result"]["data"]))
    def cabe(self, que):
        """nada se sale, nada pisa a otra cosa, y el botón grande está a la vista"""
        r = self.js("""const W = innerWidth, H = innerHeight, R = (e) => e.getBoundingClientRect(), ve = (e) => e && !e.closest('[hidden]') && e.getClientRects().length, fuera = [], pisa = [];
          for (const e of document.querySelectorAll('#sim button, #sim input, .sl-lista, .sl-lista p, .sl-m')) { if (!ve(e)) continue; const b = R(e), q = e.closest('.sm-panel'), c = q && R(q); if (!b.width) continue; if (b.left < -1 || b.right > W + 1 || (!q && (b.top < 0 || b.bottom > H + 1)) || (q && (b.left < c.left - 1 || b.right > c.right + 1))) fuera.push((e.className + ' ' + (e.innerText || '')).slice(0, 40)); }
          const L = ['.sl-lista', '.sm-hud', '.sm-bot', '.sm-lupa', '.sm-panel', '.sm-grita', '.sm-guia > *'].map((s) => [s, document.querySelector('#sim ' + s)]).filter((x) => ve(x[1]) && R(x[1]).width && getComputedStyle(x[1]).display !== 'none'); const a = L.find((x) => x[0] === '.sl-lista'); if (a) L.push(...[...a[1].children].map((e) => ['lista', e])); const F = [...document.querySelectorAll('.sl-m.borde:not([hidden])')]; for (const m of F) for (const [s, e] of [...L.filter((x) => x[0] !== '.sl-lista'), ...F.filter((x) => x !== m).map((x) => ['flecha', x]), ...[...document.querySelectorAll('.smd-pal > *')].map((x) => ['palanca', x])]) { const p = R(m), q = R(e); if (q.width && p.left < q.right - 1 && q.left < p.right - 1 && p.top < q.bottom - 1 && q.top < p.bottom - 1) pisa.push(m.innerText + ' / ' + s); }
          if (a) for (const [s, e] of L) if (e !== a[1] && s !== 'lista') { const p = R(a[1]), q = R(e); if (p.left < q.right - 1 && q.left < p.right - 1 && p.top < q.bottom - 1 && q.top < p.bottom - 1) pisa.push(s); }
          const p = document.querySelector('#sim .sm-panel'), cta = p && p.querySelector('.u-cta'), t = ve(cta) && R(cta); return { fuera, pisa, cta: !t || (t.top >= 0 && t.bottom <= H + 1), chicos: matchMedia('(pointer:coarse)').matches ? [...document.querySelectorAll('.sl-fila button, .sl-lista button, .sl-fila input')].filter(ve).filter((e) => R(e).height < 43.5).map((e) => e.innerText) : [] };""")
        di(not r["fuera"] and not r["pisa"] and r["cta"] and not r["chicos"], que + ": nada se sale ni se pisa", "" if not (r["fuera"] or r["pisa"] or r["chicos"]) and r["cta"] else r)
    def fin(self, que): self.pump(); di(not self.errors and not self.failed, que + ": sin errores en la consola", (self.errors + self.failed)[:3] or ""); self.close()


def sin():
    p = P(B + "#sim", lang="es"); di(p.fase("antes"), "sin sala: abre"); f = p.fila(); di(f and f["t"] == "Con amigos" and f["b"] == ["Crear sala"], "hay una fila «Con amigos» con «Crear sala»", f)
    pos = p.salidas(); di(pos == {**{"mano": [0, 0], "vuelo": [-48, 24]}, **({"pista": [-22, 0]} if "pista" in pos else {})}, "sin sala se sale donde siempre", pos); p.cabe("sin sala 1366"); p.foto("fila_1366_es")
    p.click("#sim .sm-panel [data-a=volar]"); p.fase("vuela", 5); time.sleep(1.5)
    di(p.js("return !document.querySelector('.sl-capa,.sl-lista') && !performance.getEntriesByType('resource').some((r) => /sim_(sala|red|otros)/.test(r.name))"), "volando solo no se baja ni se pone nada de la sala"); p.fin("sin sala")


def crear():
    p = P(B, lang="es", antes="navigator.clipboard && (navigator.clipboard.writeText = (t) => { window.__cp = t; return window.__nocp ? Promise.reject(1) : Promise.resolve(); });"); p.js("const g = document.querySelector('#gal'); if (g.open) g.close()"); time.sleep(.5); p.click("[data-tab=sim]"); p.fase("antes"); h = p.js("return history.length")
    p.click("#sim [data-a=sala]"); di(p.en(), "«Crear sala» crea la sala"); f = p.fila(); di(f["s"] == "Envía el enlace para volar juntos." and "Copiar enlace" in f["b"] and "Salir de la sala" in f["b"], "sale el enlace con sus botones", f); di(p.hash() == "#sala=" + COD and p.js("return history.length") == h, "la dirección es la de la sala, sin otra entrada en el historial")
    di(p.js("return document.activeElement.dataset.sl") == "copia", "el foco pasa a «Copiar enlace»"); p.cabe("sala creada 1366"); p.foto("creada_1366_es")
    p.click("#sim [data-sl=copia]"); time.sleep(.3); di(p.js("return __cp") == B + "#sala=" + COD and "Copiado" in p.fila()["b"], "copia el enlace entero y lo dice", p.js("return __cp"))
    p.click("#sim [data-sl=nombre]"); p.type("Ana <b>"); time.sleep(.2); di(p.js(f"return {E}.f") == "antes" and p.js("return document.querySelector('[data-sl=nombre]').value") == "Ana <b>", "se escribe el nombre sin mover el avión"); p.js(F + ".entra(1, 'Luis')"); di(p.js("return document.activeElement.dataset.sl") == "nombre", "entra alguien mientras se escribe: no se pierde el sitio"); time.sleep(.8)
    di(p.js(f"return {F}.nombres") == ["Ana <b>"] and p.js("return JSON.parse(localStorage['mech3d.sim']).nombre") == "Ana <b>", "el nombre se manda una vez y se recuerda", p.js(f"return {F}.nombres")); di(p.fila()["s"] == "2 de 8: tú, Luis", "dice quién está", p.fila()["s"])
    p.js(F + ".entra(2, '<img src=x onerror=alert(1)>')"); di("<img" in p.fila()["s"] and p.js("return !document.querySelector('#sim img')"), "un nombre con código se ve como texto"); p.js(F + ".sale(2); " + F + ".entra(3, '')"); di(p.fila()["s"].endswith("Piloto 4"), "sin nombre: Piloto 4", p.fila()["s"])
    p.key("Enter"); p.js("window.i18n.set('en')"); time.sleep(.6); f = p.fila(); di(f["t"] == "With friends" and f["s"] == "3 of 8: you, Luis, Pilot 4" and "Leave room" in f["b"] and p.js("return document.querySelector('[data-sl=nombre]').value") == "Ana <b>", "cambia de idioma dentro de la sala", f); p.foto("creada_1366_en"); p.cabe("sala en inglés"); p.js("window.i18n.set('es')"); time.sleep(.4)
    p.js("window.plane.set('paint.c1', '#22aa55')"); time.sleep(.2); a = p.js(f"return {F}.aviones.length"); p.js(f"{E}.u.d0.name = 'Otro'; {E}.u.d = null; {E}.u.sala.avion(); {E}.u.sala.avion()"); time.sleep(2.6); di(p.js(f"return {F}.aviones.length") == a + 1, "cambiar de avión o de equipo se manda una vez")
    a = p.js(f"return {F}.aviones.length"); p.click("#sim [data-a=equipo]"); time.sleep(.5); b = p.js("const b = [...document.querySelectorAll('.sq-sug button')].find((x) => x.getAttribute('aria-pressed') !== 'true'); if (b) b.click(); return b && b.innerText"); time.sleep(.5); p.click("#sim [data-a=eq-cierra]"); time.sleep(2.6); di(b and p.js(f"return {F}.aviones.length") == a + 1, "otra hélice en «Equipo y peso»: los demás reciben el avión con ella", b)
    p.click("#sim [data-sl=sale]"); time.sleep(.3); di(p.hash() == "#sim" and p.js(f"return {E}.sala === null && {F}.cerradas === 1 && !document.querySelector('.sl-capa,.sl-lista') && !document.documentElement.classList.contains('sala-on')") and p.fila()["b"] == ["Crear sala"], "«Salir de la sala» lo deja como al principio", p.fila())
    p.js("window.__nocp = 1; document.execCommand = () => false"); p.click("#sim [data-a=sala]"); p.en(); p.click("#sim [data-sl=copia]"); time.sleep(.3); di(p.js("const i = document.querySelector('[data-sl=url]'); return i.value === location.href && i.selectionEnd === i.value.length && /Cópialo/.test(document.querySelector('.sl-fila').innerText)"), "si no deja copiar, el enlace queda marcado para copiarlo a mano")
    # otro avión dentro de la sala: la galería, y se sigue en la misma sala
    v = p.js(f"return {F}.veces"); p.click("#sim [data-a=avion]"); p.wait("document.querySelector('#gal').open", 10); time.sleep(.8); p.click("#gal [data-id=biplane]"); time.sleep(1.8); p.click("#gal [data-g=use]"); time.sleep(.4)
    if p.js("const y = document.querySelector('#gal [data-g=yes]'); return !!y && y.getClientRects().length > 0"): p.click("#gal [data-g=yes]")
    p.fase("carga", 20); p.fase("antes"); time.sleep(2.6); di(p.js(f"return {F}.veces") == v and p.en() and "iplano" in str(p.js(f"return {F}.aviones.at(-1)")), "cambiar de avión: misma sala, y los demás reciben el nuevo", p.js(f"return {F}.aviones"))
    p.js("history.back()"); time.sleep(.8); di(p.js("return !document.querySelector('#sim') && location.hash === ''") and p.js(f"return {F}.cerradas") == 2, "«atrás» sale del simulador y de la sala"); p.js("history.forward()"); p.fase("antes"); di(p.en() and p.hash() == "#sala=" + COD, "«adelante» vuelve a la misma sala"); p.fin("crear")


def llega():
    for nuevo in (True, False):
        k = dict(ui=None, ask=True) if nuevo else {}; q = "persona nueva" if nuevo else "quien ya tenía avión"
        p = P(B + ("" if not nuevo else "#sala=" + COD.lower()), lang="es", antes="sessionStorage.__caso = JSON.stringify({ yo: 4 });", **k)
        if not nuevo: p.js("window.plane.gallery.close(); window.plane.template('biplane'); return 1"); time.sleep(1.5); p.settle(); nom = p.js("return window.plane.design().name"); p.js(f"location.hash = '#sala={COD}'; location.reload()"); time.sleep(1); p.wait("window.plane && window.plane.ready && window.plane.ready()", 60)
        di(p.fase("antes") and p.en(), f"{q}: el enlace abre el simulador dentro de la sala"); di(p.js("return [...document.querySelectorAll('dialog[open]')].map((d) => d.id)") == [], f"{q}: ni preguntas ni galería delante"); di(p.js(f"return {F}.o.sala") == COD and p.hash() == "#sala=" + COD, f"{q}: entra en esa sala", p.hash())
        if not nuevo: di(p.js(f"return {F}.o.avion.name") == nom, "va con su avión", nom)
        pos = p.salidas(); di(pos == {**{"mano": [-6, -2], "vuelo": [-60, 19]}, **({"pista": [-28, -2]} if "pista" in pos else {})}, f"{q}: cada uno sale de su sitio, también lanzado a mano", pos)
        p.foto("llega_nuevo_es" if nuevo else "llega_con_avion_es")
        if nuevo: p.click("#sim [data-a=taller]"); time.sleep(.8); di(p.js("return [...document.querySelectorAll('dialog[open]')].map((d) => d.id)") == ["s-modo"] and p.hash() == "", "al salir al taller, la pregunta de siempre")
        else:
            p.js("location.hash = '#sala=ABCDEFGH'"); time.sleep(.8); di(p.en() and p.js(f"return {F}.o.sala") == "ABCDEFGH", "otro enlace con el simulador abierto: pasa a esa sala")
        p.fin(q)


def encima(L):
    """nada delante del simulador al llegar por la dirección, ni al abrirse ni 4 s después (la pregunta de tamaño y material sale tarde), y el taller sirve al salir"""
    W = "return [...document.querySelectorAll('dialog[open]')].map((d) => d.id || d.className)"
    for h in L:
        for quien, k in (("nueva", dict(ui=None, ask=True)), ("sencillo", dict(ui="simple"))):
            for w, a, m in ((844, 390, True), (1366, 768, False)):
                q = f"{h.split('=')[0]}, {quien}, {w}×{a}"; p = P(B + h, w, a, mobile=m, lang="es", **k); di(p.fase("antes"), q + ": abre"); v = []
                for _ in range(16): v += p.js(W); time.sleep(.25)
                di(not v, q + ": ninguna ventana encima en 4 s", v[:3])
                p.click("#sim .sm-panel [data-a=volar]"); di(p.fase("vuela", 8), q + ": «A volar» se puede tocar"); p.js("window.simulador.cierra(); return 1"); time.sleep(1.2); d = p.js(W)
                if d == ["s-modo"]: p.click("#s-modo [data-q=simple]"); time.sleep(1.5); d = p.js(W)
                if "gal" in d: p.click("#gal [data-g=close]"); time.sleep(.8); d = p.js(W)
                di(d in ([], ["s-start"]), q + ": al salir, la pregunta que toca o ninguna", d)
                if d: p.click("#s-start [data-m=foamboard]"); time.sleep(1.5)
                di(p.js(W) == [] and p.js("return window.plane.ready() && window.plane.pieces().length > 3 && !document.documentElement.classList.contains('sim-on') && !document.documentElement.classList.contains('s-flow')"), q + ": y el taller sirve, con un avión", p.js("return [window.plane.design().name, document.documentElement.className]")); p.fin(q)


def encima_sim(): encima(["#sim"])
def encima_sala(): encima(["#sala=" + COD])


def sitios():
    s = P(B, red=False, lang="es"); L = s.js("const m = await import([...performance.getEntriesByType('resource')].map((r) => r.name).find((x) => /sim_txt\\.js/.test(x)).replace('sim_txt', 'sim_sala')); const o = []; for (const k of ['pista', 'mano', 'vuelo']) { const S = [...Array(8).keys()].map((i) => m.sitio(i, k, [0, 0, -15])); let d = 1e9; for (let i = 0; i < 8; i++) for (let j = 0; j < i; j++) d = Math.min(d, Math.hypot(...S[i].map((v, q) => v - S[j][q]))); o.push(d, Math.max(...S.map((x) => Math.abs(x[1])))); } return o") ; di(L[0] >= 4 and L[1] <= 4 and L[2] >= 4 and L[4] >= 4, "los ocho sitios, a 4 m o más unos de otros y dentro de la pista", L); s.close()


def estados():
    for caso, txt, boton in (("llena", "Sala llena.", "Crear sala"), ("limite", "Ahora no se puede entrar. Prueba más tarde.", "Reintentar"), ("fuera", "Sin conexión. Puedes volar solo.", "Reintentar")):
        p = P(B + "#sala=" + COD, lang="es", antes=f"sessionStorage.__caso = JSON.stringify({{ caso: '{caso}' }});"); p.fase("antes"); p.en(caso); f = p.fila(); di(f["s"] == txt and f["b"] == [boton], f"{caso}: lo dice y ofrece salida", f); p.foto(f"{caso}_es"); p.cabe(caso); p.click("#sim .sm-panel [data-a=volar]"); di(p.fase("vuela", 5), f"{caso}: se puede volar solo"); time.sleep(.5); p.cabe(caso + " volando"); p.fin(caso)
    p = P(B + "#sala=K7M2", lang="en"); p.fase("antes"); f = p.fila(); di(f["s"] == "The link is incomplete." and f["b"] == ["Create room"] and p.js(f"return !{F}"), "enlace cortado: lo dice y no se conecta", f); p.click("#sim [data-sl=crea]"); di(p.en() and p.hash() == "#sala=" + COD, "y desde ahí se crea otra"); p.fin("enlace cortado")
    p = P(B + "#sala=" + COD, lang="es"); p.fase("antes"); p.en(); p.js(F + ".entra(1, 'Luis')"); p.js(F + ".di('reconectando')"); f = p.fila(); di(f["s"] == "Reconectando…" and "Salir de la sala" in f["b"], "se corta: «Reconectando…»", f); p.click("#sim .sm-panel [data-a=volar]"); p.fase("vuela", 5); time.sleep(.5); di(p.js("return document.querySelector('.sl-lista p').innerText") == "Reconectando…", "volando también lo dice"); p.foto("reconecta_1366_es"); p.cabe("reconectando"); p.js(f"{F}.r.otros.clear(); {F}.di('dentro', {{ yo: 5 }}); {F}.entra(2, 'Luis')"); time.sleep(.4); di(p.js("return document.querySelector('.sl-lista p').innerText") == "" and p.fase("vuela", 1), "al volver no se avisa otra vez de cada uno, y el vuelo sigue"); p.fin("reconectando")


VUELA = """const F = window.__F, L = F.L; const pon = () => { const c = window.simulador.ui.estado(), t = performance.now() / 1000; for (const q of L) { const a = t * 0.3 + q.id * 1.1, r = 26 + q.id * 5; q.pos = [Math.cos(a) * r, 24 + Math.sin(a) * r, -10 - q.id * 2]; q.q = [Math.cos(a / 2 + 0.785), 0, 0, Math.sin(a / 2 + 0.785)]; } if (window.simulador.ui.estado()) requestAnimationFrame(pon); }; pon();"""


def vuela():
    p = P(B + "#sala=" + COD, 1366, 768, lang="es"); p.fase("antes"); p.en(); p.js(F + ".entra(1, 'Luis'); " + F + ".entra(2, 'Carolina Martíne'); " + F + ".entra(3, '')"); time.sleep(2.5); p.foto("amigos_antes_1366_es"); p.js(VUELA)
    p.js("document.querySelector('#sim [data-seg=empezar] [data-v=vuelo]').click()"); p.click("#sim .sm-panel [data-a=volar]"); p.fase("vuela", 5); time.sleep(1.5); u = p.js(f"return {F}.ult"); di(len(u["E"]["pos"]) == 3 and len(u["E"]["q"]) == 4 and u["b"] & 1 and u["m"]["thr"] > 0 and p.js(f"const a = {F}.n; await new Promise((r) => setTimeout(r, 500)); return {F}.n - a") > 10, "volando se manda el estado en cada cuadro", u["b"])
    di(p.js("return document.querySelector('.sl-lista b').innerText + ' ' + [...document.querySelectorAll('.sl-lista li')].map((x) => x.innerText)") == "4 Luis,Carolina Martíne,Piloto 4", "la lista: cuántos y quiénes"); di(p.js("return document.documentElement.classList.contains('sala-on') && document.documentElement.classList.contains('sim-vuela')"), "la página sabe que se vuela en sala (no se recarga)")
    if p.js(f"return !!{E}.u.esc.otros"):
        for c in ("piloto", "detras", "avion"):
            p.js(f"while (window.simulador.ui.estado().info.camara !== '{c}') document.querySelector('.sm-bot [data-a=camara]').click()"); time.sleep(.8); m = p.js("return [...document.querySelectorAll('.sl-m:not([hidden])')].map((e) => [e.innerText, e.classList.contains('borde')])"); di(len(m) == 3, f"cámara {c}: cada uno con su nombre o su flecha", m); p.cabe("volando, " + c); p.foto(f"vuela_{c}_1366_es")
        p.click(".sl-lista button"); time.sleep(.3); di(p.js("return document.querySelector('.sl-lista ul').hidden && !document.querySelector('.sl-m.borde:not([hidden])')"), "se pueden quitar la lista y las flechas"); p.click(".sl-lista button")
    p.js(F + ".entra(4, 'Marta')"); di(p.js("return document.querySelector('.sl-lista p').innerText") == "Marta entró", "avisa de quien entra"); p.foto("entra_1366_es"); p.js(F + ".sale(1)"); di(p.js("return document.querySelector('.sl-lista p').innerText") == "Luis salió", "y de quien sale"); time.sleep(4.8); di(p.js("return document.querySelector('.sl-lista p').innerText") == "", "el aviso se va solo")
    p.key("p"); p.fase("pausa", 3); time.sleep(.3); di(p.js(f"return {F}.ult.b") & 8, "en pausa lo dice a los demás"); p.cabe("pausa"); p.foto("pausa_1366_es"); di("Salir de la sala" in p.fila()["b"], "en pausa se puede salir de la sala"); p.click("#sim [data-sl=sale]"); time.sleep(.3); di(p.fase("pausa", 1) and p.hash() == "#sim" and p.fila() is None, "y el vuelo sigue ahí"); p.fin("volando")


def telefono():
    for w, h, l in ((390, 844, "es"), (844, 390, "en"), (844, 390, "es"), (1920, 1080, "en")):
        t = w < 1000; q = f"{w}×{h} {l}"; p = P(B + "#sala=" + COD, w, h, mobile=t, lang=l, antes="navigator.share ||= () => Promise.resolve(window.__sh = 1);"); p.fase("antes"); p.en(); p.js("document.querySelector('.sl-fila').scrollIntoView({ block: 'center' })"); time.sleep(.3); p.cabe(q + " antes"); p.foto(f"antes_{w}_{l}")
        if t: di(p.js("return document.querySelector('[data-sl=comparte]') !== null"), q + ": hay «Compartir»")
        p.js(F + ".entra(1, 'Luis'); " + F + ".entra(2, 'Carolina Martíne'); " + F + ".entra(3, ''); " + F + ".entra(4, 'Marta')"); p.js(VUELA); p.js("document.querySelector('#sim [data-seg=empezar] [data-v=vuelo]').click()"); p.click("#sim .sm-panel [data-a=volar]"); p.fase("vuela", 5); time.sleep(1.8); p.cabe(q + " volando"); p.foto(f"vuela_{w}_{l}")
        if t: p.click(".sl-lista button"); time.sleep(.7); di(p.js("return !document.querySelector('.sl-lista ul').hidden"), q + ": un toque enseña la lista"); p.cabe(q + " con la lista"); p.foto(f"lista_{w}_{l}")
        p.click("#sim [data-a=pausar]"); time.sleep(.4); p.cabe(q + " pausa"); p.foto(f"pausa_{w}_{l}"); p.fin(q)
    # el teléfono de pie, como llega de verdad: pide girarlo, y al girarlo sigue en la sala
    p = P(B + "#sala=" + COD, 390, 844, mobile=True, lang="es", girar=False); p.fase("antes"); p.en(); time.sleep(1); di(p.js("return !document.querySelector('.sm-gira').hidden"), "de pie: pide girar el teléfono"); p.size(844, 390, True); time.sleep(1); di(p.js("return document.querySelector('.sm-gira').hidden") and p.en(), "acostado: la misma sala"); p.click("#sim .sm-panel [data-a=volar]"); p.fase("vuela", 5); time.sleep(.6); di(p.js("return !!document.fullscreenElement"), "«A volar» pone pantalla completa"); p.fin("girar")


def verdad():
    """el servidor y dos navegadores: crear, entrar con el enlace, verse, renombrarse y salir"""
    a = P(B + "#sim", red=False, lang="es", antes="navigator.clipboard && (navigator.clipboard.writeText = (t) => { window.__cp = t; return Promise.resolve(); });"); a.fase("antes"); a.click("#sim [data-a=sala]")
    if not a.en(): di(False, "servidor de verdad: crear sala", a.js(f"return {E}.sala")); a.fin("verdad A"); return
    a.click("#sim [data-sl=copia]"); time.sleep(.3); u = a.js("return __cp"); di(u.startswith(B + "#sala="), "servidor de verdad: hay enlace")
    b = P(u, 844, 390, red=False, mobile=True, lang="en", ui=None, ask=True); di(b.fase("antes") and b.en(), "otro navegador entra con el enlace"); di(a.wait(f"{E}.sala.n === 2", 10) and b.wait(f"{E}.sala.n === 2", 10), "cada uno ve al otro", [a.js(f"return {E}.sala"), b.js(f"return {E}.sala")]); time.sleep(4); a.foto("verdad_antes_es"); b.foto("verdad_antes_en")
    b.js("const i = document.querySelector('[data-sl=nombre]'); i.value = 'Beto'; i.dispatchEvent(new Event('input', { bubbles: true }))"); di(a.wait(f"{E}.sala.nombres[0] === 'Beto'", 6), "el nombre llega al otro")
    for x in (a, b): x.js("document.querySelector('#sim [data-seg=empezar] [data-v=vuelo]').click(); document.querySelector('#sim .sm-panel [data-a=volar]').click()")
    time.sleep(1.5); s = a.js("const e = document.querySelector('.sl-m:not([hidden])'); return e && e.innerText"); di(s == "Beto", "volando, el avión del otro con su nombre", s); a.foto("verdad_vuela_es"); b.foto("verdad_vuela_en"); di(a.js(f"return Math.round({E}.fps)") > 25, "va fluido", a.js(f"return Math.round({E}.fps)"))
    b.js("window.simulador.cierra()"); di(a.wait(f"{E}.sala.n === 1", 8) and a.js("return document.querySelector('.sl-lista p').innerText") == "Beto salió", "al salir uno, el otro lo sabe"); b.fin("verdad B"); a.fin("verdad A")


if __name__ == "__main__":
    for q in os.environ.get("QUE", "sin,crear,llega,encima_sim,encima_sala,sitios,estados,vuela,telefono,verdad").split(","): globals()[q]()
    print(f"\n{n - len(mal)} de {n} bien" + (": MAL " + "; ".join(mal) if mal else "")); sys.exit(1 if mal else 0)
