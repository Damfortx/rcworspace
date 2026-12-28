"""Simulador, FPV y disparos, de punta a punta: el servidor público de verdad y navegadores de verdad.
  python docs/avion/tests/test_sim_combate.py [carpeta de capturas]        QUE=fpv,duelo,telefono,mandos   (cada parte, alrededor de un minuto; se pueden correr dos a la vez)
Arranca y cierra su propio servidor (puerto libre entre 8270 y 8279) y sus navegadores. Lo único fingido es quién pilota (u.piloto) y, para el duelo, dónde empieza cada avión."""
import json, math, os, signal, sys, time
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_sim_multi as SM
from test_sim_multi import P, E, di, gira, acaba

SM.FOTOS = sys.argv[1] if len(sys.argv) > 1 else None
SM.range = lambda *a: range(8270, 8280) if a == (8210, 8230) else range(*a)      # (los puertos de esta prueba)
FALSO = "window.__p = null; Object.defineProperty(navigator, 'getGamepads', { value: () => (window.__p ? [window.__p] : []) }); window.__radio = () => { __p = { index: 0, id: 'OpenTX Radiomaster TX16S Joystick (Vendor: 1209 Product: 4f54)', connected: true, mapping: '', axes: [0, 0, -1, 0, -1, -1, -1, -1], buttons: Array.from({ length: 24 }, () => ({ value: 0, pressed: false })) }; }; window.__consola = () => { __p = { index: 0, id: 'Xbox 360 Controller (STANDARD GAMEPAD Vendor: 045e Product: 028e)', connected: true, mapping: 'standard', axes: [0, 0, 0, 0], buttons: Array.from({ length: 17 }, () => ({ value: 0, pressed: false })) }; };"
TI = f"{E}.u.sala.tiros.estado()"
# vuela recto y nivelado, a su altura; y si hay a quién, corrige para apuntarle (como quien persigue)
RECTO = """const u = window.simulador.ui.estado().u, S = u.S, h0 = u.E.alt, g0 = Math.min(1, (S.inicio && S.inicio.gas || 0.5) * 1.15), K = (v, t = 1) => Math.max(-t, Math.min(t, v)), caza = %s, fuego = %s;
  u.piloto = (e, m) => { const [w, x, y, z] = e.q, fi = Math.atan2(2 * (w * x + y * z), 1 - 2 * (x * x + y * y)), th = Math.asin(K(2 * (w * y - x * z))), r = Math.atan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z)), o = caza && u.sala && u.sala.cerca(e); let q = K(-1.2 * r, 0.6), baja = h0 - e.alt; if (o) { let d = Math.atan2(o.pos[1] - e.pos[1], o.pos[0] - e.pos[0]) - r; d = Math.atan2(Math.sin(d), Math.cos(d)); q = K(2.2 * d, 0.7); baja = -o.pos[2] - e.alt + Math.hypot(o.pos[0] - e.pos[0], o.pos[1] - e.pos[1]) * 0.03; }
    return { thr: K(g0 + 0.05 * baja + (o ? 0.12 : 0)), ail: K(1.4 * (q - fi) - 0.18 * e.w[0]), ele: K(0.06 * baja + 0.12 * e.vel[2] - 1.2 * th - 0.25 * e.w[1] + 0.5 * (1 / Math.cos(K(fi, 1.1)) - 1)), rud: 0, ...(fuego ? { fuego: true } : {}) }; }; return 1"""


class Q(P):
    def goto(self, url):
        self.ws.s.settimeout(60)
        if url == "about:blank": self.ws.call("Page.addScriptToEvaluateOnNewDocument", source=getattr(self, "antes", "")); 
        return super().goto(url)

    def ti(self): return self.js(f"return {TI}")
    def cam(self): return self.js(f"return {E}.info.camara")
    def tecla(self, tipo, key, code, vk): self.ws.call("Input.dispatchKeyEvent", type=tipo, key=key, code=code, windowsVirtualKeyCode=vk)
    def a(self, n, e, d, rumbo=0.0, v=None):
        """pone el avión, volando, en otro sitio y con otro rumbo (la física sigue desde ahí)"""
        return self.js(f"const u = {E}.u, i = u.S.inicio || {{}}, V = {v if v else 'Math.hypot(...u.E.vel)'}, q = u.E.q, h = {rumbo} / 2, th = {math.radians(3)} / 2; u.S.pon({{ modo: 'libre', pos: [{n}, {e}, {d}], vel: [V * Math.cos({rumbo}), V * Math.sin({rumbo}), 0], q: [Math.cos(h) * Math.cos(th), -Math.sin(h) * Math.sin(th), Math.cos(h) * Math.sin(th), Math.sin(h) * Math.cos(th)] }}); u.E = u.S.estado; return u.E.pos")

    def pisan(self):
        """lo de volar que se pisa o se sale"""
        return self.js("""const W = innerWidth, H = innerHeight, L = ['.sm-hud', '.sm-bot', '.sm-lupa', '.tb-boton', '.sl-lista > button', '.sl-lista > ul', '.sm-guia', '.tb-dice', '.sm-grita', '.fp-ir span', '.sl-m.borde:not([hidden])', '.smd-pal > .L', '.smd-pal > .R'].flatMap((s) => [...document.querySelectorAll('#sim ' + s)].map((e) => [s, e])).filter(([, e]) => e.getClientRects().length && getComputedStyle(e).display !== 'none').map(([s, e]) => [s, e.getBoundingClientRect()]).filter(([, b]) => b.width && b.height), o = [];
          for (let i = 0; i < L.length; i++) { const [s, a] = L[i]; if (a.left < -1 || a.top < -1 || a.right > W + 1 || a.bottom > H + 1) o.push(s + ' se sale ' + [a.left, a.top, a.right, a.bottom].map(Math.round)); for (let j = i + 1; j < L.length; j++) { const [t, b] = L[j]; if (a.left < b.right - 1 && b.left < a.right - 1 && a.top < b.bottom - 1 && b.top < a.bottom - 1) o.push(s + ' / ' + t); } } return o""")


def pagina(url, w=1366, h=768, antes=FALSO, **k):
    Q.antes = antes; return Q(url, w, h, **k)


def aire(p, piloto=(False, False)):
    p.js("document.querySelector('#sim [data-seg=empezar] [data-v=vuelo]').click(); document.querySelector('#sim .sm-panel [data-a=volar]').click(); return 1"); p.fase("vuela", 8); p.js(RECTO % tuple(json.dumps(x) for x in piloto))


ACTITUD = f"""const s = {E}, c = s.u.esc.cam, m = c.matrixWorld.elements, e = c.matrixWorldInverse.elements, L = [...document.querySelectorAll('.fp-h i')], a = L[0].getBoundingClientRect(), b = document.querySelector('.fp').getBoundingClientRect();
  return {{ q: [...s.E.q], pos: [...s.E.pos], ade: [-m[8], -m[9], -m[10]], arr: [m[4], m[5], m[6]], c: [m[12], m[13], m[14]], fov: c.fov, tr: L[0].style.transform, op: L[0].style.opacity, w: b.width, h: b.height, vis: s.u.esc.a.caja.max.x - s.u.esc.a.caja.min.x, A: s.u.esc.a.caja.min.x, G: s.u.esc.a.G.position.x }}"""


def fpv():
    web = SM.Web(); p = None
    try:
        for lang, w, h, movil in (("es", 1366, 768, False), ("en", 844, 390, True)):
            t = f"{w}×{h} {lang}"; p = pagina(web.url + "/workshop#sim", w, h, mobile=movil, lang=lang); p.fase("antes"); antes = p.js("return localStorage['mech3d.sim'] || ''"); aire(p); time.sleep(.6); di(p.cam() == "piloto" and p.js("return document.querySelector('.fp').hidden && !document.querySelector('.tb')"), f"{t}: solo, se empieza desde el suelo, sin nada nuevo encima")
            p.click(".sm-bot [data-a=fpv]"); time.sleep(.3); di(p.cam() == "avion" and p.js("return document.querySelector('.sm-bot [data-a=fpv]').getAttribute('aria-pressed') === 'true' && !document.querySelector('.fp').hidden"), f"{t}: un toque en «FPV» entra"); time.sleep(6.5 if movil else .6); p.foto(f"fpv_{'tel' if movil else 'pc'}_{lang}"); x = p.pisan(); di(not x, f"{t}: nada se pisa ni se sale", x or "")
            peor = [0, 0, 0, 9]
            for k in range(8):                                       # dando vueltas de campana y picados: la vista es la del avión
                f, th, r = (.0, .9, 2.2, 3.1, -1.4, .3, -2.6, .1)[k], (.0, .4, -.5, .2, .7, -1.1, .1, 1.2)[k], (.0, 1, 2, 3, -2, -1, .5, 2.5)[k]; cf, sf, ct, st, cr, sr = math.cos(f/2), math.sin(f/2), math.cos(th/2), math.sin(th/2), math.cos(r/2), math.sin(r/2)
                q = [cf*ct*cr + sf*st*sr, sf*ct*cr - cf*st*sr, cf*st*cr + sf*ct*sr, cf*ct*sr - sf*st*cr]; p.js(f"const u = {E}.u; u.S.pon({{ modo: 'libre', pos: [30, 20, -60], vel: [15, 0, 0], q: {json.dumps(q)} }}); u.E = u.S.estado; await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(() => setTimeout(r, 0)))); return 1"); v = p.js(ACTITUD)
                ned = lambda a: [a[1], a[0], -a[2]]; i = math.radians(-3); morro = gira(v["q"], [math.cos(i), 0, -math.sin(i)]); techo = gira(v["q"], [-math.sin(i), 0, -math.cos(i)]); peor[0] = max(peor[0], SM.grados(morro, ned(v["ade"])), SM.grados(techo, ned(v["arr"]))); c = [a - b for a, b in zip(ned(v["c"]), v["pos"])]; ex = gira(v["q"], [1, 0, 0]); peor[3] = min(peor[3], sum(a * b for a, b in zip(c, ex)) * 1000 + v["A"] + v["G"]); peor[1] = max(peor[1], math.dist(c, [0, 0, 0]))
                if float(v["op"]) and v["tr"]:                       # la línea del horizonte cae sobre el horizonte dibujado: dos puntos suyos, llevados a dirección, miden 0° de altura
                    n = [float(a) for a in __import__("re").findall(r"-?[\d.]+(?=px|deg)", v["tr"])]; F = v["h"] / 2 / math.tan(math.radians(v["fov"] / 2)); de = [a for a in v["ade"]]; up = v["arr"]; dr = [de[1]*up[2] - de[2]*up[1], de[2]*up[0] - de[0]*up[2], de[0]*up[1] - de[1]*up[0]]
                    for s in (-80, 80):
                        X, Y = n[0] + s * math.cos(math.radians(n[2])), n[1] + s * math.sin(math.radians(n[2])); d = [F * de[j] + X * dr[j] - Y * up[j] for j in range(3)]; peor[2] = max(peor[2], abs(math.degrees(math.asin(d[2] / math.hypot(*d)))))
            di(peor[0] < 1.2, f"{t}: la cámara gira con el avión (morro y alabeo), 8 posturas", f"peor {peor[0]:.2f}°"); di(peor[3] > 0, f"{t}: va por delante de todo lo suyo: no se ve por dentro", f"{peor[3]:.0f} mm"); di(peor[2] < 1.2, f"{t}: la línea del horizonte, sobre el horizonte", f"peor {peor[2]:.2f}°")
            p.click(".sm-bot [data-a=volar]"); p.fase("vuela", 5); di(p.cam() == "avion", f"{t}: al volver a empezar, sigue en FPV")
            if not movil:
                p.key("v"); time.sleep(.2); c1 = p.cam(); p.key("c"); time.sleep(.2); c2 = p.cam(); p.key("v"); time.sleep(.2); c3 = p.cam(); p.key("v"); time.sleep(.2); di([c1, c2, c3, p.cam()] == ["piloto", "detras", "avion", "detras"], f"{t}: la tecla V entra y sale a la vista de antes", [c1, c2, c3, p.cam()]); p.key("v"); time.sleep(.2)
                p.goto(web.url + "/workshop?x=1#sim"); p.fase("antes"); aire(p); di(p.cam() == "avion", f"{t}: se recuerda al volver a entrar")
                p.js("__consola(); return 1"); time.sleep(.4); p.js("__p.axes[0] = 0.6; await new Promise((r) => setTimeout(r, 200)); __p.axes[0] = 0; __p.buttons[1] = { value: 1, pressed: true }; await new Promise((r) => setTimeout(r, 200)); __p.buttons[1] = { value: 0, pressed: false }; return 1"); di(p.cam() == "detras", f"{t}: el botón B de un mando también", p.cam())
            r = p.js("const L = []; let a = performance.now(); for (let k = 0; k < 120; k++) { await new Promise((r) => requestAnimationFrame(r)); const b = performance.now(); L.push(b - a); a = b; } L.sort((x, y) => x - y); return [L[60], L[113], L[119]].map((v) => Math.round(v * 10) / 10)"); di(r[0] < 30, f"{t}: fluido", f"ms por cuadro p50/p95/máx {r}"); p.fin(t); p = None
    finally: acaba(web, p)


def dos(web, w=1366, h=768, movil=False):
    B = web.url + "/workshop"; a = pagina(B + "#sim", w, h, mobile=movil, lang="es"); a.fase("antes"); a.js("document.querySelector('#sim [data-a=sala]').click(); return 1"); a.en(); a.nombre("Ana"); u = a.js("return location.href")
    b = pagina(u, 1366, 768, lang="en"); b.fase("antes"); b.en(); b.nombre("Beto"); di(a.ven(["Beto"]) and b.ven(["Ana"]) and a.formas(1) and b.formas(1), "Ana y Beto, en la misma sala"); return a, b, u


def cola(a, b, m=22, alto=-45):
    """Beto delante, Ana detrás, los dos hacia el norte"""
    b.a(-60, 0, alto); a.a(-60 - m, 0, alto - 1.5)


def duelo():
    web = SM.Web(); a = b = c = None
    try:
        a, b, u = dos(web); f = a.js("const e = document.querySelector('.sl-com'); e.scrollIntoView({ block: 'center' }); return [e.innerText, !!e.querySelector('[role=switch]')]"); g = b.js("const e = document.querySelector('.sl-com'); e.scrollIntoView({ block: 'center' }); return [e.innerText, !!e.querySelector('[role=switch]')]"); di(f[1] and not g[1] and "Sí" in f[0] and "On" in g[0], "los dos ven «Combate» encendido; sólo Ana, que creó la sala, puede cambiarlo", [f, g]); a.foto("panel_pc_es"); b.foto("panel_pc_en")
        a.click("#sim [data-sl=combate]"); di(b.wait("document.querySelector('.sl-com').innerText.includes('Off')", 5), "Ana lo apaga y Beto lo ve"); time.sleep(2.2); a.click("#sim [data-sl=combate]"); di(b.wait("document.querySelector('.sl-com').innerText.includes('On')", 5), "y lo enciende")
        aire(b); aire(a, (True, True)); a.click(".sm-bot [data-a=fpv]"); b.js("const q = document.querySelector('.sm-bot [data-a=camara]'); q.click(); return 1"); cola(a, b); time.sleep(1.5); di(a.ti()["disparos"] == 0 or a.ti()["on"], "en el aire, con sus marcadores", a.ti()); vio = {"mira": 0, "humo": 0, "trazas": 0}; t = time.time(); foto = 0
        while time.time() - t < 45 and not (a.ti()["yo"] or [0, 0])[1]:
            x, y = a.ti(), b.ti(); vio["mira"] |= x["blanco"] is not None; vio["trazas"] = max(vio["trazas"], y["vivas"])
            if y["yo"] and y["yo"][0] < 6 and foto < 2: a.foto(f"duelo_fpv_pc_es_{foto}"); b.foto(f"duelo_toca_pc_en_{foto}"); foto += 1
            if b.js(f"return {E}.f") != "vuela": break
            if math.dist(a.js(f"return {E}.E.pos"), b.js(f"return {E}.E.pos")) > 90 and x["yo"] and not x["yo"][1]: cola(a, b); time.sleep(1.2)
            time.sleep(.15)
        di(a.wait(f"({TI}.yo || [0, 0])[1] === 1", 3), "Ana persigue, dispara y derriba a Beto", a.ti()); di(vio["mira"] and vio["trazas"] > 0, "con el punto de adelanto a la vista, y Beto ve sus trazadoras", vio); a.foto("duelo_derriba_pc_es")
        di(b.wait(f"{TI}.abatido || {E}.f === 'fin'", 3), "Beto cae sin mando"); b.foto("duelo_cae_pc_en"); s = b.js("return document.querySelector('.tb-dice').innerText"); di(s == "Ana shot you down", "y sabe quién fue", s); di(a.js("return document.querySelector('.tb-dice').innerText") == "Derribaste a Beto", "Ana también")
        T0 = time.time(); a.js(RECTO % ("false", "false")); di(b.wait(f"{E}.f === 'fin' && !!{E}.E.roto", 14), "llega al suelo y se rompe con la física de siempre", b.js(f"return [{E}.f, {E}.E.roto && {E}.E.roto.que]")); time.sleep(1.6); b.foto("duelo_suelo_pc_en"); di(b.js("return getComputedStyle(document.querySelector('.sm-panel')).display") == "none", "sin panel por medio"); di(b.fase("vuela", 12), "y sale otra vez solo", f"{time.time() - T0:.1f} s desde el derribo")
        di(b.wait(f"({TI}.yo || [0])[0] === 6 && {TI}.escudo", 4), "entero y protegido", b.ti()); b.foto("duelo_vuelve_pc_en"); r = [a.ti()["p"], b.ti()["p"]]; di(r[0] == r[1] and sorted(r[0].values()) == [[6, 0, 1], [6, 1, 0]], "el mismo marcador en las dos pantallas", r); s = [a.js("return document.querySelector('.tb-c small').innerText"), a.js("return document.querySelector('.sl-lista ul').innerText"), b.js("return document.querySelector('.tb-c').title")]; di(s[0] == "1 – 0" and "Beto · 0–1" in s[1] and s[2] == "Shot down: 0. Went down: 1.", "y escrito", s)
        # se corta la red de Ana: vuelve con lo suyo
        a.ws.call("Network.emulateNetworkConditions", offline=True, latency=0, downloadThroughput=-1, uploadThroughput=-1); a.js(f"for (const k of ['close']) {{}} return 1"); a.ws.call("Network.emulateNetworkConditions", offline=False, latency=0, downloadThroughput=-1, uploadThroughput=-1)
        web.para(); a.en("reconectando", 8); k = a.ti(); di(k["on"] is False and a.fase("vuela", .5), "sin conexión no hay combate, y se sigue volando", k); web.abre(); di(a.en(t=40) and b.en(t=40) and a.wait(f"{TI}.on", 5), "vuelve la conexión: vuelve el combate", a.ti())
        a.ws.call("Input.dispatchKeyEvent", type="keyUp", key="x"); pe = a.pisan(), b.pisan(); di(not pe[0] and not pe[1], "nada se pisa", pe if pe[0] or pe[1] else ""); a.fin("Ana", True); b.fin("Beto", True); a = b = None
    finally: acaba(web, a, b, c)


def telefono():
    """el teléfono acostado: las dos palancas y el botón a la vez, con dedos de verdad (varios puntos en la misma pantalla)"""
    web = SM.Web(); a = b = None
    try:
        a, b, u = dos(web, 844, 390, True); a.js("const e = document.querySelector('.sl-com'); e.scrollIntoView({ block: 'center' }); return 1"); a.foto("panel_tel_es"); r = a.js("return document.querySelector('.sl-com button').getBoundingClientRect().height"); di(r >= 43.5, "el interruptor, al tamaño del dedo", r); aire(b)
        a.js("document.querySelector('#sim [data-seg=empezar] [data-v=vuelo]').click(); document.querySelector('#sim .sm-panel [data-a=volar]').click(); return 1"); a.fase("vuela", 8); a.a(-60, 0, -70); time.sleep(1.4)
        di(a.js("const e = document.querySelector('.tb-boton'); return !!e && !e.hidden && e.getBoundingClientRect().width >= 70"), "el botón de disparar está a la vista"); R = a.js("return ['.smd-pal > .L', '.smd-pal > .R', '.tb-boton'].map((s) => { const b = document.querySelector(s).getBoundingClientRect(); return [b.left + b.width / 2, b.top + b.height / 2, b.width]; })"); di(all(math.dist(R[2][:2], R[k][:2]) > (R[2][2] + R[k][2]) / 2 for k in (0, 1)), "y no pisa las palancas", R)
        L, D, F = R; pt = lambda i, x, y: {"x": x, "y": y, "id": i, "radiusX": 8, "radiusY": 8, "force": 1}; toca = lambda tipo, *q: a.ws.call("Input.dispatchTouchEvent", type=tipo, touchPoints=list(q)); m = lambda: a.js(f"const m = {E}.m; return [m.thr, m.ail, m.ele, m.fuego, m.fuente].map((v) => typeof v === 'number' ? Math.round(v * 100) / 100 : v)")
        l0, d0, f0 = pt(1, L[0], L[1] - 20), pt(2, D[0], D[1]), pt(3, F[0], F[1]); toca("touchStart", l0); toca("touchStart", l0, d0); d1 = pt(2, D[0] + 22, D[1] + 6); toca("touchMove", l0, d1); x0 = m(); toca("touchStart", l0, d1, f0); time.sleep(.3); x1 = m(); n0 = a.ti()["disparos"]; d2 = pt(2, D[0] - 22, D[1]); toca("touchMove", l0, d2, f0); time.sleep(1.1); x2, n1 = m(), a.ti()["disparos"]; a.foto("tel_dispara_es"); pe = a.pisan(); toca("touchEnd", f0); time.sleep(.3); x3 = m(); n2 = a.ti()["disparos"]; time.sleep(.5); n3 = a.ti()["disparos"]; toca("touchEnd")
        di(not x0[3] and x1[3] and x1[1] > .3 and x2[1] < -.3 and x2[3] and x2[0] > .6 and x2[4] == "dedos", "tres dedos a la vez: gas, palanca (moviéndose) y disparo", [x0, x1, x2]); di(n1 - n0 >= 5, "dispara mientras se vuela", n1 - n0); di(not x3[3] and n3 == n2 and x3[1] < -.3, "se suelta sólo el botón: deja de disparar y la palanca sigue", [x3, n2, n3]); di(not pe, "844×390: nada se pisa", pe or "")
        a.a(-60, 0, -70); a.click(".sm-bot [data-a=fpv]"); time.sleep(6); a.a(-60, 0, -70); time.sleep(.5); a.foto("tel_fpv_es"); pe = a.pisan(); di(not pe, "844×390 en FPV: nada se pisa", pe or ""); a.js("window.i18n.set('en'); return 1"); time.sleep(.6); a.foto("tel_fpv_en"); pe = a.pisan(); di(not pe, "…ni en inglés", pe or "")
        a.size(390, 844, True); time.sleep(.8); a.a(-60, 0, -70); time.sleep(.4); a.foto("tel_pie_fpv_en"); pe = a.pisan(); di(not pe, "390×844 en FPV: nada se pisa", pe or ""); a.click(".sm-bot [data-a=fpv]"); time.sleep(.5); a.a(-60, 0, -70); time.sleep(.3); a.foto("tel_pie_en"); pe = a.pisan(); di(not pe, "390×844 desde el suelo: nada se pisa", pe or ""); a.size(844, 390, True); time.sleep(.5)
        f = a.js(f"return {E}.fps"); di(f > 25, "fluido", round(f)); a.click(".sm-bot [data-a=pausar]"); time.sleep(.3); di(a.js("return document.querySelector('.tb-boton').getClientRects().length") == 0, "en pausa no hay botón"); a.click("#sim [data-sl=sale]"); time.sleep(.4); a.js("document.querySelector('#sim .sm-panel [data-a=seguir]').click(); return 1"); time.sleep(.6)
        di(a.js("return !document.querySelector('.tb,.tb-c,.tb-boton')") and a.fase("vuela", 1), "al salir de la sala no queda nada de los disparos, y se sigue volando"); a.fin("teléfono"); b.fin("Beto"); a = b = None
    finally: acaba(web, a, b)


def mandos():
    """la radio y el mando: lo guardado no cambia, y disparar se asigna como lo demás"""
    web = SM.Web(); p = None
    G = {"v": 1, "usar": None, "modo": 2, "mandos": {"OpenTX Radiomaster TX16S Joystick (Vendor: 1209 Product: 4f54)": {"v": 1, "clase": "radio", "hecho": True, "modo": 2, "f": {"ail": {"src": "a0", "min": -0.98, "cen": 0.01, "max": 0.97}, "ele": {"src": "a1", "min": 0.99, "cen": 0, "max": -0.99}, "thr": {"src": "a2", "min": -1, "cen": -1, "max": 1}, "rud": {"src": "a3", "min": -1, "cen": 0, "max": 1}}, "par": None,
         "ac": {"flap": {"srcs": ["a4"], "pos": None, "min": -1, "max": 1, "modo": "sigue", "inv": False}, "camara": {"srcs": ["b0"], "pos": ["0", "1"], "min": 0, "max": 1, "modo": "cambio", "inv": False}}, "aj": {k: {"alto": 0.9, "bajo": 0.5, "expo": 0.1, "zona": 0, "trim": 0.01} for k in ("ail", "ele", "rud")}}}}
    try:
        g = json.dumps(json.dumps(G)); p = pagina(web.url + "/workshop#sim", antes=FALSO + f"if (!localStorage['mech3d.sim.mando']) localStorage['mech3d.sim.mando'] = {g}; __radio();", lang="es"); p.fase("antes"); M = "const M = await import(performance.getEntriesByType('resource').find((r) => /sim_mando\\.js/.test(r.name)).name); "
        r = p.js(M + "__p.axes[0] = 0.5; await new Promise((r) => setTimeout(r, 200)); M.guarda(); const a = M.lee(); __p.axes[0] = 0; return [JSON.parse(localStorage['mech3d.sim.mando']), a.ail, a.fuego, a.fpv]"); di(r[0] == G, "lo guardado de la TX16S queda igual, letra por letra", "" if r[0] == G else r[0]); di(abs(r[1] - 0.4425) < .06 and r[2] is False and r[3] is False, "y vuela igual, sin nada asignado a disparar", r[1:])
        p.click("#sim [data-a=control]"); time.sleep(.5); p.js("document.querySelector('.smd details[data-d=ac]').open = true; return 1"); time.sleep(.3); s = p.js("return [...document.querySelectorAll('.smd .acc')].map((e) => e.querySelector('b').innerText)"); di("Disparar" in s and "Vista FPV" in s, "«Disparar» y «Vista FPV» se asignan como los demás", s); p.js("document.querySelector('[data-ac=fuego]').scrollIntoView({ block: 'center' }); return 1"); p.click(".smd [data-a=asig][data-k=fuego]"); time.sleep(.3)
        p.js("__p.axes[5] = 1; await new Promise((r) => setTimeout(r, 1500)); return 1"); r = p.js(M + "const a = M.lee().fuego; __p.axes[5] = -1; const b = M.lee().fuego; return [a, b, JSON.parse(localStorage['mech3d.sim.mando']).mandos[__p.id]]"); c = G["mandos"][list(G["mandos"])[0]]; q = r[2]; f = q["ac"].pop("fuego", None); di(r[0] is True and r[1] is False and f and f["srcs"] == ["a5"], "un interruptor de la radio dispara mientras está puesto", [r[:2], f]); di(q == c, "y lo demás de la radio sigue como estaba"); p.foto("control_radio_es"); p.click(".smd [data-a=quita][data-k=fuego]"); time.sleep(.2); p.js("document.querySelector('.smd header [data-a=cierra]').click(); return 1")
        # un mando de consola guardado antes de que hubiera disparos
        r = p.js(M + "__consola(); __p.axes[1] = 0.8; await new Promise((r) => setTimeout(r, 300)); __p.axes[1] = 0; const a = M.cfg().ac; __p.buttons[7] = { value: 1, pressed: true }; const f = M.lee().fuego; __p.buttons[7] = { value: 0, pressed: false }; return [a.fuego && a.fuego.srcs, a.fpv && a.fpv.srcs, f, M.lee().fuego, Object.keys(a).length]"); di(r == [["b7"], ["b1"], True, False, 9], "un mando de consola: RT dispara, B es la vista FPV", r)
        r = p.js(M + """const id = __p.id, viejo = { v: 1, clase: 'consola', hecho: true, modo: 2, f: { ail: { src: 'a2', min: -1, cen: 0, max: 1 } }, ac: { camara: { srcs: ['b1'], pos: ['0', '1'], min: 0, max: 1, modo: 'toque', inv: false } } }; const o = M.importa(JSON.stringify({ tipo: 'mech3d-control', v: 1, cfg: viejo })), a = Object.keys(M.cfg().ac).sort().join(); M.quita('fuego'); return [o.ok, a, Object.keys(M.cfg().ac).join(), JSON.parse(localStorage['mech3d.sim.mando']).mandos[id].n]"""); di(r == [True, "camara,fuego", "camara", 2], "uno guardado de antes: se añade donde el botón está libre, y si se quita no vuelve", r)
        # el teclado: Espacio lanza, y sólo soltado y vuelto a apretar dispararía
        p.js("window.__p = null; return 1"); p.js(M + "M.usa('teclado'); return 1"); p.tecla("rawKeyDown", " ", "Space", 32); a = p.js(M + "return M.lee().fuego"); p.tecla("keyUp", " ", "Space", 32); b = p.js(M + "return M.lee().fuego"); di(a is True and b is False, "Espacio dispara mientras se aprieta", [a, b]); p.fin("mandos"); p = None
    finally: acaba(web, p)


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, lambda *a: sys.exit("cortada"))      # (con «timeout», que también cierre su servidor)
    for q in os.environ.get("QUE", "fpv,duelo,telefono,mandos").split(","):
        try: globals()[q]()
        except Exception as x: di(False, f"{q}: se cortó", repr(x)[:900])
    print(f"\n{SM.n - len(SM.mal)} de {SM.n} bien" + (": MAL " + "; ".join(SM.mal) if SM.mal else "")); sys.exit(1 if SM.mal else 0)
