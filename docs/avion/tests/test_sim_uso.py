"""Simulador: lo que hace una persona y no sale en las otras pruebas (radio desde cero, cambiar de radio, desenchufar, atrás, primera visita, teléfono, buscador, quien no sabe volar).
  python docs/avion/tests/test_sim_uso.py URL [carpeta de capturas]        QUE=radio,visita,novato,telefono        Mandos fingidos: navigator.getGamepads."""
import base64, os, sys, time
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ui_cdp import Page

B, FOTOS = sys.argv[1].rstrip("/") + "/avion", sys.argv[2] if len(sys.argv) > 2 else None
E = "window.simulador.ui.estado()"
mal, n = [], 0
FALSO = """window.__p = []; navigator.getGamepads = () => { const o = [null, null, null, null]; for (const p of window.__p) o[p.index] = p; return o; };
window.R = { z: (ms) => new Promise((r) => setTimeout(r, ms)), quita(i) { __p = __p.filter((x) => x.index !== i); },
  radio(o = {}) { const p = { index: 0, id: 'OpenTX Radiomaster TX16S Joystick (Vendor: 1209 Product: 4f54)', connected: true, mapping: '', axes: Array(8).fill(0), buttons: Array.from({ length: 24 }, () => ({ value: 0, pressed: false })), s: { ail: 0, ele: 0, rud: 0, thr: -1 }, sw: [-1, -1, -1, -1], ch: ['ail', 'ele', 'thr', 'rud'], ...o }; __p = __p.filter((x) => x.index !== p.index).concat(p); R.pon(p); return p; },
  pon(p) { const s = p.s, m = p.mez ? { ...s, ail: (s.ele + s.ail) / 2, ele: (s.ele - s.ail) / 2 } : s; p.axes = [...p.ch.map((k) => m[k] + (Math.random() - .5) * .006), ...p.sw]; },
  sw(p, i, v) { if (i < 4) { p.sw[i] = v; R.pon(p); } else p.buttons[i - 4] = { value: v > 0 ? 1 : 0, pressed: v > 0 }; },
  consola(i = 0) { const p = { index: i, id: 'Xbox 360 Controller (STANDARD GAMEPAD Vendor: 045e Product: 028e)', connected: true, mapping: 'standard', axes: [0, 0, 0, 0], buttons: Array.from({ length: 17 }, () => ({ value: 0, pressed: false })) }; __p = __p.filter((x) => x.index !== i).concat(p); return p; },
  async a(p, k, v, ms = 250) { const d = p.s[k], q = Math.max(2, Math.round(ms / 16)); for (let i = 1; i <= q; i++) { p.s[k] = d + (v - d) * i / q; R.pon(p); await R.z(16); } } };"""


def di(ok, que, x=""):
    global n
    n += 1
    if not ok: mal.append(que)
    print(("bien  " if ok else "MAL   ") + que + (f"  · {x}" if x != "" else ""), flush=True)

FALSO += "try { const o = JSON.parse(localStorage['mech3d.sim'] || '{}'); if (!('asi' in o)) { o.asi = 1; localStorage['mech3d.sim'] = JSON.stringify(o); } } catch (e) {}"      # el teléfono de pie, sin la pantalla «Gira el teléfono» (esa la prueba test_sim_giro.py)


class P(Page):
    def __init__(self, url, w=1366, h=768, **k): self._u = url; super().__init__("about:blank", w, h, **k)
    def goto(self, url):
        if url == "about:blank": self.ws.call("Page.addScriptToEvaluateOnNewDocument", source=FALSO); url = self._u
        return super().goto(url)
    def tecla(self, code, key, abajo=True): self.ws.call("Input.dispatchKeyEvent", type="keyDown" if abajo else "keyUp", code=code, key=key)
    def toque(self, code, key, t=.1): self.tecla(code, key); time.sleep(t); self.tecla(code, key, False)
    def fase(self, f, t=90): return self.wait(f"window.simulador && window.simulador.ui && {E} && {E}.f === '{f}'", t)
    def e(self): return self.js(f"const e = {E}; return e && {{ f: e.f, src: e.m.fuente, thr: e.m.thr, alt: e.E && e.E.alt, roto: !!(e.E && e.E.roto), h2: (document.querySelector('.sm-panel h2') || {{}}).innerText }}")
    def dlg(self): return self.js("return [...document.querySelectorAll('dialog[open]')].map((d) => d.id || d.className)")
    def foto(self, x):
        if FOTOS: os.makedirs(FOTOS, exist_ok=True); r = self.ws.call("Page.captureScreenshot", format="jpeg", quality=72); open(os.path.join(FOTOS, x + ".jpg"), "wb").write(base64.b64decode(r["result"]["data"]))
    def fin(self, que): self.pump(); di(not self.errors and not self.failed, que + ": sin errores en la consola", (self.errors + self.failed)[:3] or ""); self.close()


L = "const M = await import('/static/plane/sim_mando.js?v=1'), r = M.lee(); return [r.ail, r.ele, r.rud, r.thr, r.flap, r.tren, r.rec].map((x) => Math.round(x * 10) / 10)"


def radio():
    p = P(B + "#sim-mando", ui=None, ask=True, lang="es"); time.sleep(2)
    di(p.dlg() == ["smd"], "#sim-mando en la primera visita: sólo la pantalla del control, sin preguntas ni galería encima", p.dlg())
    p.js("window.a = R.radio(); await R.z(200); await R.a(a, 'ail', 1); await R.a(a, 'ail', 0)"); time.sleep(.3)
    p.js("document.querySelector('.smd details[data-d=ac] summary').click()"); time.sleep(.2)
    for k, m in (("flap", "R.sw(a,0,0); await R.z(400); R.sw(a,0,1); await R.z(400); R.sw(a,0,-1)"), ("rec", "R.sw(a,2,1); await R.z(300); R.sw(a,2,-1)"), ("tren", "R.sw(a,5,1); await R.z(300); R.sw(a,5,-1)"), ("pausa", "R.sw(a,4,1); await R.z(300); R.sw(a,4,-1)")):
        p.click(f".smd [data-a=asig][data-k={k}]"); time.sleep(.3); p.js(m); p.wait("!document.querySelector('.acc.oye')", 6)
    r = []
    for v in (-1, 0, 1, -1): p.js(f"for (const i of [0, 2, 5]) R.sw(a, i, {v}); await R.z(80)"); r.append(p.js(L)[4:])
    di([x[0] for x in r] == [0, .5, 1, 0] and r[2][2] == 1 and r[3][2] == 0 and r[2][1] == 1 and r[3][1] == 0, "interruptores: manda la posición, aunque al asignarlos se suban y se bajen", r)
    di(p.js("const g = JSON.parse(localStorage['mech3d.sim.mando']), c = Object.values(g.mandos)[0]; c.ac.flap.modo = 'toque'; localStorage['mech3d.sim.mando'] = JSON.stringify(g); location.reload(); return 1") == 1, "se guarda"); time.sleep(1); p.wait("window.plane && window.plane.ready && window.plane.ready() && document.querySelector('#smd')", 60)
    p.js("window.a = R.radio(); R.sw(a, 0, 1); await R.z(300)"); di(p.js(L)[4] == 1, "al recargar sigue configurada, y lo que se guardó como pulsador se corrige", p.js(L))
    p.click(".smd header [data-a=cierra]"); time.sleep(.6); di(p.dlg() == ["s-modo"], "al cerrar, en el taller, la pregunta de siempre", p.dlg()); p.click("#s-modo [data-q=full]"); time.sleep(1); p.js("const g = document.querySelector('#gal'); if (g.open) g.close()")
    p.click("[data-tab=sim]"); p.fase("antes"); p.click("#sim [data-a=control]"); time.sleep(.4); p.js("history.back()"); time.sleep(.6); di(p.dlg() == [] and p.e()["f"] == "antes" and p.js("return location.hash") == "#sim", "«atrás» con el control abierto cierra el control, no el simulador")
    di(p.js("return !document.querySelector('[data-seg=ayuda]')"), "con radio no se ofrece la ayuda")
    p.click("#sim [data-v=vuelo]"); p.click("#sim [data-a=volar]"); time.sleep(.6); g = p.js(f"return {E}.u.S.inicio.gas"); p.js("await R.a(a, 'thr', -.4)"); x = p.e()["thr"]; p.js("await R.a(a, 'thr', .9)"); y = p.e()["thr"]; p.js("await R.a(a, 'thr', 0)"); time.sleep(.1); z = p.e()["thr"]
    di(abs(x - g) < .01 and y > .9 and abs(z - .5) < .03, "empezar en el aire: tocar el gas no corta el motor; al alcanzarlo, manda la palanca", [g, x, y, z])
    p.js("R.quita(0)"); time.sleep(.5); e = p.e(); di(e["f"] == "pausa" and "desenchufó" in e["h2"] and "teclado" in p.js("return document.querySelector('#sim .u-cta').innerText"), "desenchufar en vuelo: pausa y dice qué hacer", e["h2"]); p.foto("desenchufado")
    p.js("R.radio({ ...a }); a = __p[0]; await R.z(400)"); di(p.e()["h2"] == "El control volvió", "al enchufarla otra vez lo dice")
    p.click("#sim [data-a=seguir]"); time.sleep(.3); p.js("R.quita(0)"); time.sleep(.4); g = p.js(f"return {E}.u.thr"); p.click("#sim [data-a=seguir]"); time.sleep(.3); e = p.e(); di(e["src"] == "teclado" and abs(e["thr"] - g) < .02, "seguir con el teclado: con el gas que llevaba", [g, e["thr"]])
    p.js("R.radio({ ...a }); a = __p[0]; await R.z(300); await R.a(a, 'ail', .6); await R.a(a, 'ail', 0)"); di(p.e()["src"] == "mando", "y al mover la radio vuelve a mandar ella")
    p.js("R.quita(0); await R.z(300); window.b = R.radio({ id: 'EdgeTX Radiomaster Boxer Joystick (Vendor: 1209 Product: 4f54)' }); await R.z(300)"); q = p.e()["src"]; p.js("await R.a(b, 'ail', 1); await R.a(b, 'ail', 0)"); time.sleep(.2); di(q == "perdido" and p.e()["src"] == "mando" and "Boxer" in p.js(f"return {E}.m.nombre"), "cambiar de radio: la nueva manda cuando se mueve")
    p.fin("radio")


def visita():
    p = P(B + "#sim", ui=None, ask=True, lang="en"); di(p.fase("antes") and p.dlg() == [], "primera visita por #sim: nada delante", p.dlg()); time.sleep(1.5); di(p.dlg() == [], "ni un momento después")
    p.click("#sim [data-a=taller]"); time.sleep(.6); di(p.dlg() == ["s-modo"], "la pregunta sale al entrar al taller"); p.click("#s-modo [data-q=full]"); time.sleep(1); di(p.dlg() == ["gal"], "y luego la galería de la primera visita"); p.js("document.querySelector('#gal').close()")
    p.click("#ind-b"); time.sleep(.3); p.type("radio"); time.sleep(.3); di(p.js("return document.querySelector('#ind [data-i]').dataset.i") == "sim-mando", "el buscador encuentra «Set up my radio»"); p.click("#ind [data-i=sim-mando]"); time.sleep(.8); di(p.dlg() == ["smd"], "y la abre"); p.click(".smd header [data-a=cierra]"); time.sleep(.3)
    p.click("[data-tab=sim]"); p.fase("antes"); p.click("#ind-b"); time.sleep(.3); p.type("colors"); time.sleep(.3); p.key("Enter"); time.sleep(1.2); di(p.js("return !document.querySelector('#sim') && location.hash === ''"), "buscar otra cosa desde el simulador: sale para que se vea"); p.fin("visita")


def novato():
    for ay in (1, 0):
        p = P(B + "#sim", lang="es"); p.fase("antes"); p.js(f"localStorage['mech3d.sim'] = '{{\"ayuda\":{ay}}}'; location.reload()"); time.sleep(1); p.fase("antes"); p.click("#sim [data-a=volar]"); time.sleep(.3); p.toque("Space", " "); time.sleep(.5)
        if ay: di("para girar" in p.js("return document.querySelector('.sm-guia').innerText"), "tras lanzarlo dice con qué teclas se vuela")
        p.tecla("ArrowRight", "ArrowRight"); t0 = time.time(); a = 0
        while time.time() - t0 < 8: a = max(a, abs(p.js(f"const F = await import('/static/plane/sim_fisica.js?v=1'); return {E}.E.roto ? 999 : F.euler({E}.E.q)[0] * 57.3"))); time.sleep(.1)
        p.tecla("ArrowRight", "ArrowRight", False)
        if ay:
            time.sleep(3); e = p.e(); q = p.js(f"const F = await import('/static/plane/sim_fisica.js?v=1'); return Math.abs(F.euler({E}.E.q)[0] * 57.3)"); di(e["f"] == "vuela" and a < 60 and q < 15, "con ayuda: la tecla a fondo 8 s inclina y gira sin volcarlo; al soltar se endereza", [round(a), round(q), round(e["alt"], 1)]); p.foto("novato")
        else: di(a > 80, "sin ayuda, el avión tal cual: vuelca", round(a))
        p.fin("novato")


def telefono():
    p = P(B + "#sim", 390, 844, mobile=True, ui=None, ask=True, lang="es"); di(p.fase("antes") and p.dlg() == [], "teléfono: entra directo")
    r = p.js("const c = document.querySelector('#sim .u-cta').getBoundingClientRect(); return [...document.querySelectorAll('.sm-seg')].map((e) => Math.round(c.top - e.getBoundingClientRect().bottom))"); di(len(r) == 3 and min(r) >= 0, "de pie se ven viento, empezar y ayuda sin que el botón los tape", r)
    p.click("#sim [data-a=control]"); time.sleep(.4); p.click(".smd [data-m='1']"); time.sleep(.3); di("Elevador · Timón" in p.js("return document.querySelector('.cual').innerText.replace(/\\n/g, ' ')"), "se puede elegir modo 1 para los dedos"); p.click(".smd header [data-a=cierra]"); time.sleep(.3)
    p.click("#sim [data-v=vuelo]"); p.click("#sim [data-a=volar]"); time.sleep(.8); g = p.e()["thr"]; y = p.js("const c = document.querySelector('.smd-pal .R'), b = c.getBoundingClientRect(), i = c.querySelector('i').getBoundingClientRect(); return (b.top + b.height / 2 - i.top - i.height / 2) / b.width"); di(abs(y - (2 * g - 1) * .36) < .03, "la palanca del gas sale dibujada donde está el gas", [g, y])
    p.click("#sim [data-a=pausar]"); time.sleep(.4); p.click("#sim [data-a=seguir]"); time.sleep(.4); di(abs(p.e()["thr"] - g) < .02, "pausa y seguir: el gas no se corta", [g, p.e()["thr"]])
    p.js("window.c = R.consola(0); await R.z(200); c.axes[0] = .8; await R.z(200); c.axes[0] = 0"); time.sleep(.3); e = p.e(); di(e["src"] == "mando" and abs(e["thr"] - g) < .02 and p.js("return document.querySelector('.sm-dedos').hidden"), "un mando por Bluetooth en pleno vuelo: toma el avión con su gas", e["thr"]); p.fin("teléfono")


for q in os.environ.get("QUE", "radio,visita,novato,telefono").split(","): globals()[q]()
print(f"\n{n - len(mal)} de {n} bien" + (": MAL " + "; ".join(mal) if mal else "")); sys.exit(1 if mal else 0)
