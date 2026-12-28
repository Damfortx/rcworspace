"""Simulador: la pestaña, la pantalla de antes de volar, el vuelo y el resumen, con el navegador de verdad (ui_cdp.py). Necesita el servidor en marcha.
  python docs/avion/tests/test_sim_ui.py [http://127.0.0.1:8682] [carpeta de capturas]
El mando que haya enchufado al computador se esconde: la prueba usa teclado y dedos."""
import os, sys, time, urllib.request
sys.dont_write_bytecode = True
AQUI = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, AQUI)
from ui_cdp import Page

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8682"
FOTOS = sys.argv[2] if len(sys.argv) > 2 else None
E = "window.simulador.ui.estado()"
mal, hechas = [], 0


def di(ok, que, dato=""):
    global hechas
    hechas += 1
    if not ok:
        mal.append(que)
    print(("bien  " if ok else "MAL   ") + que + (f"  · {dato}" if dato != "" else ""), flush=True)


class P(Page):
    def goto(self, url):
        self.ws.call("Page.addScriptToEvaluateOnNewDocument", source="navigator.getGamepads = () => window.__pads || []; try { const o = JSON.parse(localStorage['mech3d.sim'] || '{}'); if (!('asi' in o)) { o.asi = 1; localStorage['mech3d.sim'] = JSON.stringify(o); } } catch (e) {}")
        return super().goto(url)

    def tecla(self, code, key, abajo=True, vk=0):
        self.ws.call("Input.dispatchKeyEvent", type="keyDown" if abajo else "keyUp", code=code, key=key, windowsVirtualKeyCode=vk)

    def toque(self, code, key):
        self.tecla(code, key); time.sleep(0.12); self.tecla(code, key, False); time.sleep(0.25)

    def fase(self, f, t=60):
        return self.wait(f"window.simulador && window.simulador.ui && {E} && {E}.f === '{f}'", t)

    def foto(self, n):
        if FOTOS:
            os.makedirs(FOTOS, exist_ok=True); self.shot(os.path.join(FOTOS, n + ".png"))

    def fin(self):
        self.p.kill()


def cabe(p, que):
    r = p.js("""const W = innerWidth, H = innerHeight, sim = document.querySelector('#sim').getBoundingClientRect(), fuera = [];
      for (const e of document.querySelectorAll('#sim button, #sim .sm-hud > div, #sim .sm-grita, #sim .sm-guia, #sim h2')) { const b = e.getBoundingClientRect(); if (!b.width) continue; const q = e.closest('.sm-panel'), c = q && q.getBoundingClientRect(); if (b.left < -1 || b.right > W + 1 || (!q && (b.top < 0 || b.bottom > H + 1)) || (q && (b.left < c.left - 1 || b.right > c.right + 1))) fuera.push((e.innerText || e.getAttribute('aria-label') || '').slice(0, 30)); }
      const cta = document.querySelector('#sim .sm-panel .u-cta'), t = cta && cta.getBoundingClientRect(); return { ancho: document.documentElement.scrollWidth <= W, fuera, cta: !t || (t.top >= 0 && t.bottom <= H + 1 && t.height >= 44) };""")
    di(r["ancho"] and not r["fuera"], f"{que}: nada se sale", r["fuera"] or "")
    di(r["cta"], f"{que}: el botón grande se ve sin deslizar")


def lados(p):
    """izquierda y arriba: qué mandos se mueven y hacia dónde"""
    return p.js(f"""const u = {E}.u; return Object.fromEntries(u.esc.a.mandos.map((m) => [m.group + (m.side > 0 ? 'R' : m.side < 0 ? 'L' : ''), +m.g.toFixed(1)]));""")


def escritorio():
    p = P(f"{BASE}/avion", 1366, 768, lang="es")
    p.wait("window.simulador", 60)
    di(p.js("const b = [...document.querySelectorAll('[data-tab=sim]')]; return b.length === 1 && b[0].innerText.trim() === 'Simulador' && b[0].getClientRects().length === 1"), "pestaña «Simulador» en la barra")
    di(p.js("return !performance.getEntriesByType('resource').some((r) => /sim_(ui|escena|fisica|modelo)/.test(r.name))"), "sin abrirla no se baja nada más")
    d0 = p.js("return JSON.stringify(window.plane.design())")
    p.js("const g = document.querySelector('#gal'); if (g && g.open) g.close(); return 1")
    p.click("[data-tab=sim]")
    di(p.fase("antes", 120), "abre y prepara el avión")
    di(p.js("return location.hash === '#sim' && document.querySelector('[data-tab=sim]').getAttribute('aria-current') === 'page'"), "la pestaña queda marcada y con su dirección")
    f = p.js("return [...document.querySelectorAll('.sm-fila')].map((e) => [e.dataset.fila, e.classList[1], e.innerText.replace(/\\n/g, ' ')])")
    di([x[0] for x in f] == ["servos", "control", "equipo"] and all(x[1] == "ok" for x in f), "servos, control y equipo, en verde", f)
    cabe(p, "antes de volar"); p.foto("antes_1366_es")
    p.tecla("ArrowRight", "ArrowRight"); time.sleep(0.6); a = lados(p); p.tecla("ArrowRight", "ArrowRight", False)
    di(a.get("aileronR", 0) > 3 and a.get("aileronL", 0) < -3, "derecha: el alerón derecho sube y el izquierdo baja", a)
    p.tecla("ArrowDown", "ArrowDown"); time.sleep(0.6); a = lados(p); p.tecla("ArrowDown", "ArrowDown", False)
    di(max(a.get("elevatorR", 0), a.get("elevator", 0)) > 3, "atrás: el elevador sube", a)
    # otro equipo, sólo para volar
    p.click("#sim [data-a=equipo]"); time.sleep(0.4); w0 = p.js(f"return {E}.Mo.masa")
    p.js("const s = document.querySelector('.sm-dlg [data-k=b]'); s.selectedIndex = s.options.length - 1; s.dispatchEvent(new Event('change')); return 1"); p.foto("equipo_es"); p.click(".sm-dlg [data-ok]")
    time.sleep(0.5); p.fase("antes", 60); w1 = p.js(f"return {E}.Mo.masa"); di(w1 > w0 + 0.02, "otra batería: cambia el peso del modelo", f"{w0:.3f} → {w1:.3f} kg")
    di(p.js("return JSON.stringify(window.plane.design())") == d0, "el avión del taller no cambia")
    # en el aire
    p.click("#sim [data-seg=empezar] [data-v=vuelo]"); p.click("#sim [data-a=volar]"); di(p.fase("vuela", 5), "«A volar» en el aire"); time.sleep(1.5)
    e = p.js(f"const e = {E}; return [e.E.V, e.E.alt, e.E.gas, e.E.roto, e.u.S.inicio.gas]"); di(e[0] > 4 and e[1] > 8 and not e[3] and abs(e[2] - e[4]) < 0.03, "vuela con el gas que hace falta", [round(x, 2) if isinstance(x, (int, float)) else x for x in e])
    cabe(p, "volando"); p.foto("vuela_1366_es")
    for c in ("detras", "avion", "piloto"):
        p.toque("KeyC", "c"); di(p.js(f"return {E}.info.camara") == c, f"tecla C: cámara {c}"); time.sleep(0.4); p.foto(f"camara_{c}")
    h0 = p.js("return JSON.stringify(window.plane.design())"); di(h0 == d0, "las teclas de volar no tocan el taller")
    p.toque("KeyP", "p"); di(p.fase("pausa", 3), "tecla P: pausa"); t = p.js(f"return {E}.E.t"); time.sleep(0.5); di(p.js(f"return {E}.E.t") == t, "en pausa no corre el tiempo"); cabe(p, "pausa"); p.foto("pausa_1366_es")
    p.click("#sim [data-seg=viento] [data-v='2']"); p.click("#sim [data-a=seguir]"); time.sleep(0.8); v = p.js(f"return Math.hypot(...{E}.E.viento)"); di(v > 2, "el viento cambia sin empezar de nuevo", round(v, 1))
    p.toque("KeyL", "l"); a = p.js(f"const e = {E}.E.t, t = performance.now(); await new Promise((r) => setTimeout(r, 1500)); return ({E}.E.t - e) / (performance.now() - t) * 1000"); di(a < 0.42, "cámara lenta", round(a, 2)); p.toque("KeyL", "l")
    # se estrella: morro abajo
    p.js(f"{E}.u.piloto = () => ({{ ele: -1, thr: 1 }}); return 1"); di(p.fase("fin", 40), "al chocar, termina"); time.sleep(1.8); p.js(f"{E}.u.piloto = null; return 1")
    L = p.js("return [document.querySelector('.sm-panel h2').innerText, ...[...document.querySelectorAll('.sm-paso li')].map((x) => x.innerText)]"); di(L[0] == "Se rompió" and 1 <= len(L) - 1 <= 3, "dice qué pasó, en tres líneas como mucho", L); cabe(p, "al chocar"); p.foto("choque_1366_es")
    p.click("#sim .sm-panel [data-a=volar]"); time.sleep(0.8); di(p.js(f"const e = {E}; return e.f === 'vuela' && !e.E.roto && e.an.t < 3"), "un toque y vuelve a empezar")
    # pérdida: el aviso
    p.js(f"{E}.u.piloto = (E) => ({{ ele: E.t < 9 ? 1 : 0, thr: 0 }}); return 1"); di(p.wait("!document.querySelector('.sm-grita').hidden && /Pierde fuerza/.test(document.querySelector('.sm-grita').innerText)", 14), "avisa cuando el ala pierde fuerza"); p.foto("pierde_1366_es"); p.js(f"{E}.u.piloto = null; return 1")
    # idioma en marcha y salir
    p.js("window.i18n.set ? window.i18n.set('en') : 0; return 1"); time.sleep(0.6)
    if p.js("return document.documentElement.lang") == "en":
        di(p.js("return document.querySelector('.sm-hud .v small').innerText") == "Speed", "cambia de idioma sin recargar")
    p.js("window.simulador.cierra(); return 1"); time.sleep(0.5)
    di(p.js("return !document.querySelector('#sim') && !document.documentElement.classList.contains('sim-on') && location.hash === '' && JSON.stringify(window.plane.design()) === " + repr(d0)), "al salir, el taller está como estaba")
    p.pump(); di(not p.errors and not p.failed, "sin errores en la consola", (p.errors + p.failed)[:4]); p.fin()


def circuito():
    """con el piloto automático de la física: despega o se lanza, da una vuelta y aterriza; el resumen es de aterrizaje"""
    p = P(f"{BASE}/avion#sim", 1920, 960, lang="en"); di(p.fase("antes", 120), "entrando por la dirección #sim")
    src = open(os.path.join(AQUI, "sim_piloto.mjs"), encoding="utf8").read()
    p.foto("antes_1920_en"); p.js("window.__src = " + __import__("json").dumps(src) + "; return 1")
    p.js(f"""const m = await import(URL.createObjectURL(new Blob([window.__src], {{ type: 'text/javascript' }}))), F = await import('/static/plane/sim_fisica.js?v=1'), u = {E}.u; let q = null, t = 0;
      document.querySelector('#sim [data-seg=empezar] [data-v=mano]').click(); document.querySelector('#sim [data-a=volar]').click(); q = m.piloto(u.S, u.Mo, F.euler, {{ dura: 12 }}); window.__q = q;
      u.piloto = (E) => {{ const d = Math.max(0.001, E.t - t); t = E.t; return q.manda(d); }}; return 1""")
    p.click("#sim .sm-guia [data-a=lanzar]")
    for k in range(4):
        time.sleep(3); p.foto(f"circuito_{k}")
    ok = p.wait(f"{E}.f === 'fin'", 150); e = p.js(f"const e = {E}; return [e.f, window.__q.fase, e.E.roto, e.an.toca, Math.round(e.fps), +e.ms.toFixed(2), +e.msP.toFixed(2)]")
    L = p.js("return [...document.querySelectorAll('.sm-panel h2, .sm-paso li')].map((x) => x.innerText)"); di(ok and L and L[0] == "You landed", "da una vuelta y aterriza", [L, e]); p.foto("aterriza_1920_en")
    p.pump(); di(not p.errors and not p.failed, "circuito: sin errores", (p.errors + p.failed)[:4]); p.fin()


def elige(p, tipo):
    """la galería, como una persona: el avión, «Usar» y, si pregunta, «Sí»"""
    p.wait("document.querySelector('#gal').open", 10); time.sleep(0.8); p.click(f"#gal [data-id={tipo}]"); time.sleep(1.8); p.click("#gal [data-g=use]"); time.sleep(0.4)
    if p.js("const y = document.querySelector('#gal [data-g=yes]'); return !!y && y.getClientRects().length > 0"):
        p.click("#gal [data-g=yes]")


PESO = "const B = window.plane.balance(), kg = B && !B.wait ? (B.M + (B.src ? (B.ballast || 0) + (B.aft || 0) : 0)) / 1000 : 0, e = " + E + "; return [+kg.toFixed(4), +e.Mo.masa.toFixed(4), e.Mo.nombre, window.plane.design().name, document.querySelector('.sm-nom').innerText.split('\\n')[0], +e.u.esc.a.vano.toFixed(2), window.plane.method()]"


def materiales():
    """el que vuela es SIEMPRE el del taller: material, avión cambiado dentro del simulador y cambios hechos en el taller"""
    p = P(f"{BASE}/avion#sim", 1366, 768, lang="es"); p.fase("antes", 120)
    p.click("#sim [data-a=avion]"); elige(p, "biplane"); p.fase("carga", 20); di(p.fase("antes", 90), "cambiar de avión sin salir del simulador"); r = p.js(PESO); di("iplano" in r[3] and "iplano" in r[4] and abs(r[0] - r[1]) < 0.003, "biplano: el modelo es el nuevo y pesa lo del taller", r)
    for m in ("foamboard", "balsa", "print3d"):
        p.click("#sim [data-a=taller]"); time.sleep(0.5); p.click(f"#fab-sel [data-fab={m}]"); time.sleep(0.4); p.click("[data-tab=sim]"); ok = p.fase("antes", 90); r = p.js(PESO); di(ok and r[6] == m and abs(r[0] - r[1]) < 0.003, f"{m}: el mismo peso que en el taller", r[:2]); p.foto(f"material_{m}")
    v0 = r[5]; p.click("#sim [data-a=taller]"); time.sleep(0.4); p.js("window.plane.set('wing.span', 1200); return 1"); time.sleep(2); p.settle(); p.click("[data-tab=sim]"); p.fase("antes", 90); r = p.js(PESO); di(1.15 < r[5] / v0 < 1.25 and abs(r[0] - r[1]) < 0.003, "volver al taller, alargar el ala y volver: vuela el cambiado", [v0] + r)
    p.click("#sim [data-a=avion]"); elige(p, "fw_zagi"); p.fase("carga", 20); p.fase("antes", 90); r = p.js(PESO); di(abs(r[0] - r[1]) < 0.003 and "olante" in r[3], "ala volante: mismo peso", r); p.pump(); di(not p.errors and not p.failed, "materiales: sin errores", (p.errors + p.failed)[:4]); p.fin()


def telefono(w, h, lang):
    p = P(f"{BASE}/avion#sim", w, h, mobile=True, lang=lang); n = f"{w}×{h} {lang}"; di(p.fase("antes", 120), f"{n}: abre"); time.sleep(0.5); cabe(p, n + " antes"); p.foto(f"antes_{w}_{lang}")
    p.js("document.querySelector('#sim [data-seg=empezar] [data-v=vuelo]').click(); return 1"); p.click("#sim .sm-panel [data-a=volar]"); time.sleep(1.2)
    r = p.js(f"const c = document.querySelector('.sm-dedos'); return [{E}.f, {E}.m.fuente, !c.hidden && c.children.length > 0, getComputedStyle(document.querySelector('#bar')).display]"); di(r[0] == "vuela" and r[1] == "dedos" and r[2] and r[3] == "none", f"{n}: vuela con dos palancas y a pantalla entera", r); cabe(p, n + " volando"); p.foto(f"vuela_{w}_{lang}")
    p.click("#sim [data-a=pausar]"); time.sleep(0.4); cabe(p, n + " pausa"); p.foto(f"pausa_{w}_{lang}"); p.pump(); di(not p.errors and not p.failed, f"{n}: sin errores", (p.errors + p.failed)[:4]); p.fin()


if __name__ == "__main__":
    urllib.request.urlopen(BASE + "/avion", timeout=20).read()
    que = os.environ.get("QUE", "escritorio,circuito,materiales,telefono").split(",")
    if "escritorio" in que: escritorio()
    if "circuito" in que: circuito()
    if "materiales" in que: materiales()
    if "telefono" in que:
        for a in ((390, 844, "es"), (844, 390, "en"), (390, 844, "en"), (844, 390, "es")): telefono(*a)
    print(f"\n{hechas - len(mal)} de {hechas} bien" + (": MAL " + "; ".join(mal) if mal else "")); sys.exit(1 if mal else 0)
