"""Simulador, de principio a fin y en la página de verdad: abrir un avión, «Simulador», ver servos/control/equipo, volar con una radio fingida (8 canales, como EdgeTX por USB) o con
teclas, despegar, dar una vuelta, dejarlo sin velocidad, aterrizar, estrellarlo, empezar otra vez, volver al taller, cambiar la batería de sitio o el motor y ver si se nota.
  python docs/avion/tests/test_sim_vuelo.py URL carpeta [tipo,tipo…]      QUE=radio,teclas,cambios   LANG_=es|en   MECH3D_WORK/DATA propios en el servidor
La radio la mueve sim_vuelta.mjs desde la propia página, un cuadro por detrás, y pasa por sim_mando.js como la de una persona: si un sentido está mal, no vuela."""
import json, os, re, sys, time, urllib.request
sys.dont_write_bytecode = True
AQUI = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, AQUI)
from ui_cdp import Page

BASE, FOTOS = sys.argv[1], sys.argv[2]
DIEZ = "trainer_low,sailplane_t,biplane,warbird,fw_zagi,canard,jet_edf,twin_body,amphibian,aero3d"
TIPOS = (sys.argv[3] if len(sys.argv) > 3 else DIEZ).split(",")
E = "window.simulador.ui.estado()"
IDIOMA = os.environ.get("LANG_", "es")
mal, hechas = [], 0
os.makedirs(FOTOS, exist_ok=True)


def di(ok, que, dato=""):
    global hechas
    hechas += 1
    if not ok:
        mal.append(que)
    print(("bien  " if ok else "MAL   ") + que + (f"  · {dato}" if dato != "" else ""), flush=True)


FUENTE = re.sub(r"^export ", "", open(os.path.join(AQUI, "sim_piloto.mjs"), encoding="utf8").read(), flags=re.M) + "\n" + re.sub(r"^import .*$", "", open(os.path.join(AQUI, "sim_vuelta.mjs"), encoding="utf8").read(), flags=re.M)
# la radio: canales AETR; el elevador hacia delante es + y el gas va de −1 a 1
RADIO = """window.__radio = { index: 0, id: 'Radiomaster TX16S Joystick (Vendor: 1209 Product: 4f54)', connected: true, mapping: '', timestamp: 1, axes: [0, 0, -1, 0, 0, 0, 0, 0], buttons: Array.from({ length: 24 }, () => ({ value: 0, pressed: false })) };
  navigator.getGamepads = () => (window.__hayRadio ? [window.__radio] : []);
  window.__mueve = (m) => { const a = window.__radio.axes; a[0] = m.ail || 0; a[1] = -(m.ele || 0); a[2] = 2 * (m.thr || 0) - 1; a[3] = m.rud || 0; };"""
VUELA = """if (!window.__V) { window.__V = await import(URL.createObjectURL(new Blob([window.__src], { type: 'text/javascript' }))); window.__F = await import('/static/plane/sim_fisica.js?v=1'); }
  const u = %s.u, o = %s; window.__v = window.__V.vuelta(u.S, u.Mo, window.__F.euler, o); const v = window.__v, S0 = u.S, R = window.__reg = { px: [], dt: [], t0: performance.now(), gris: 0 }; let t = 0, k = 0;
  const cada = () => { if (window.__v !== v || u.S !== S0) return; requestAnimationFrame(cada); if (u.f !== 'vuela') return; const e = u.E, d = e.t - t; t = e.t; if (d > 0 && !u.enMano) window.__mueve(v.manda(d));
    if (++k %% 10 === 0) { const c = u.esc.cam, r = Math.hypot(e.pos[1] + 11, e.pos[0], -e.pos[2] - 1.7); R.px.push([+e.t.toFixed(1), Math.round(r), Math.round(u.esc.a.vano / r / (2 * Math.tan(c.fov / 2 * Math.PI / 180)) * innerHeight), +c.fov.toFixed(1), +(-e.pos[2]).toFixed(1)]); } }; requestAnimationFrame(cada); return 1"""


class P(Page):
    def goto(self, url):
        self.ws.call("Page.addScriptToEvaluateOnNewDocument", source=RADIO + f"window.__hayRadio = {json.dumps(getattr(P, 'radio', True))};")
        return super().goto(url)

    def fase(self, f, t=60):
        return self.wait(f"window.simulador && window.simulador.ui && {E} && {E}.f === '{f}'", t)

    def foto(self, n):
        self.shot(os.path.join(FOTOS, n + ".png"))

    def tecla(self, code, key, abajo=True):
        self.ws.call("Input.dispatchKeyEvent", type="keyDown" if abajo else "keyUp", code=code, key=key)

    def vuela(self, o):
        self.js("window.__src = " + json.dumps(FUENTE + "\nexport { vuelta };" if "export function vuelta" not in FUENTE else FUENTE) + "; return 1")
        self.js(VUELA % (E, json.dumps(o)))


def elige(p, tipo):
    """del taller, por la galería y como una persona"""
    p.js("const g = document.querySelector('#gal'); if (!g.open) window.plane.gallery.open({}); return 1"); p.wait("document.querySelector('#gal').open", 10); time.sleep(0.7)
    p.click(f"#gal [data-id={tipo}]"); time.sleep(1.5); p.click("#gal [data-g=use]"); time.sleep(0.4)
    if p.js("const y = document.querySelector('#gal [data-g=yes]'); return !!y && y.getClientRects().length > 0"): p.click("#gal [data-g=yes]")
    p.wait("!document.querySelector('#gal').open", 10); time.sleep(0.4); p.settle(600)


def radio(tipo):
    p = P(f"{BASE}/avion", 1600, 900, lang=IDIOMA); n = tipo
    try:
        elige(p, tipo); d0 = p.js("return JSON.stringify(window.plane.design())"); p.click("[data-tab=sim]"); di(p.fase("antes", 120), f"{n}: abre el simulador")
        f = p.js("return [...document.querySelectorAll('.sm-fila')].map((e) => [e.dataset.fila, e.classList[1], e.innerText.replace(/\\n/g, ' ')])"); di([x[0] for x in f] == ["servos", "control", "equipo"] and all(x[1] != "mal" for x in f) and "TX16S" in f[1][2], f"{n}: servos, control y equipo", f)
        # la radio mueve el avión de la pantalla, en su sitio
        g = lambda: p.js(f"return Object.fromEntries({E}.u.esc.a.mandos.map((m) => [m.sup + '.' + m.group + (m.side > 0 ? 'R' : m.side < 0 ? 'L' : ''), +m.g.toFixed(1)]))")
        p.js("window.__mueve({ ail: 1 }); return 1"); time.sleep(0.5); a = g(); p.js("window.__mueve({ ele: 1 }); return 1"); time.sleep(0.5); b = g(); p.js("window.__mueve({ rud: 1 }); return 1"); time.sleep(0.5); c = g(); p.js("window.__mueve({}); return 1")
        der = [v for k, v in a.items() if re.match(r"wing.*(aileron|elevon).*R$", k)]; izq = [v for k, v in a.items() if re.match(r"wing.*(aileron|elevon).*L$", k)]; sube = [v for k, v in b.items() if re.search(r"elev", k)]; can = tipo == "canard"
        tim = [v for k, v in c.items() if "rudder" in k]; di(der and min(der) > 3 and max(izq) < -3 and sube and (max(sube) < -3 if can else min(sube) > 3) and (not tim or min(tim) > 3), f"{n}: palanca a la derecha, atrás y timón, cada mando a su lado", [der, izq, sube, tim])
        p.foto(f"{n}_1_antes"); emp = p.js(f"return {E}.empezar"); p.click("#sim .sm-panel [data-a=volar]"); p.fase("vuela", 5)
        nm = p.js(f"return !{E}.Mo.motores.length"); p.vuela({})
        if emp == "mano":
            time.sleep(0.5); p.foto(f"{n}_2_mano"); p.js(f"window.__mueve({{ thr: {E}.u.S.inicio.gas }}); return 1"); time.sleep(0.6); p.click("#sim .sm-guia [data-a=lanzar]")
        visto = set(); t0 = time.time()
        while time.time() - t0 < 200:
            e = p.js(f"const e = {E}; return [e.f, window.__v.fase, e.E.t, e.E.alt, document.querySelector('.sm-grita').hidden ? '' : document.querySelector('.sm-grita').innerText, Math.hypot(e.E.pos[0], e.E.pos[1] + 11)]")
            if e[0] != "vuela": break
            k = {"rueda": "3_rueda" if e[2] > 2.5 else None, "sube": "4_sube" if e[3] > 4 else None, "circuito": "5_vuelta" if e[2] > 16 else None, "pierde": "6_pierde" if e[4] else None, "baja": "7_baja" if e[3] < 5 else None}.get(e[1])
            if k and k not in visto: visto.add(k); p.foto(f"{n}_{k}")
            if e[1] == "circuito" and e[2] > 24 and "5b" not in visto: visto.add("5b"); p.foto(f"{n}_5b_vuelta")
            if e[4]: visto.add(e[4])
            time.sleep(0.15)
        H = p.js(f"const e = {E}; return {{ ...window.__v.H, f: e.f, roto: e.E.roto, fps: Math.round(e.fps), ms: +e.ms.toFixed(2), V: +(e.an.max * 3.6).toFixed(0), px: window.__reg.px, hel: e.E.helice }}"); px = H.pop("px"); q = sorted(x[2] for x in px)
        time.sleep(1.2); L = p.js("return [...document.querySelectorAll('.sm-panel h2, .sm-paso li')].map((x) => x.innerText)"); p.foto(f"{n}_8_tierra")
        di(H["f"] == "fin" and not H["roto"], f"{n}: despega, da una vuelta y aterriza", {k: H[k] for k in ("despega", "donde", "giro", "tope", "V", "fps", "ms", "hel")}); di(abs(H["giro"]) > (150 if nm else 240), f"{n}: ha dado la vuelta", round(H["giro"]))
        di(bool(H["perdida"]) or tipo == "canard", f"{n}: tirando sin gas suelta el ala y sale", [H["perdida"], H["sale"]]); di(tipo == "canard" or any("fuerza" in x or "lift" in x for x in visto), f"{n}: la pantalla avisa"); print("      resumen:", L, "· tamaño en pantalla (px de lado a lado):", "mín", q[0], "10 %", q[len(q) // 10], "medio", q[len(q) // 2], "· lejos", max(x[1] for x in px), "m", flush=True)
        # otra vez, y al suelo de morro
        p.js("window.__mueve({}); return 1"); p.click("#sim .sm-panel [data-a=volar]"); time.sleep(0.5); di(p.js(f"const e = {E}; return e.f === 'vuela' && e.an.t < 2 && !e.E.roto"), f"{n}: volver a empezar")
        p.vuela({}); 
        if emp == "mano": p.js(f"window.__mueve({{ thr: {E}.u.S.inicio.gas }}); return 1"); time.sleep(0.4); p.js(f"document.querySelector('#sim .sm-guia [data-a=lanzar]').click(); return 1")
        p.wait(f"{E}.E.alt > 12 && window.__v.fase !== 'rueda'", 30); p.js("window.__v = null; window.__mueve({ ele: -1, thr: 0.6 }); return 1"); ok = p.fase("fin", 25); time.sleep(0.35); p.foto(f"{n}_9_choque"); time.sleep(1.7); L = p.js("return [...document.querySelectorAll('.sm-panel h2, .sm-paso li')].map((x) => x.innerText)"); p.foto(f"{n}_9b_choque"); di(ok and p.js(f"return !!{E}.E.roto"), f"{n}: de morro al suelo, se rompe y lo cuenta", L)
        p.js("window.__mueve({}); return 1"); p.click("#sim .sm-panel [data-a=taller]"); time.sleep(0.5); di(p.js("return !document.querySelector('#sim') && JSON.stringify(window.plane.design())") == d0, f"{n}: de vuelta en el taller, el avión como estaba")
        p.pump(); di(not p.errors and not p.failed, f"{n}: sin errores", (p.errors + p.failed)[:3])
    finally:
        p.close()


def pega(p):                                                # cómo responde: a ganar velocidad, a la palanca y soltándolo. Mismo aire y mismas órdenes, por la radio
    p.click("#sim [data-seg=empezar] [data-v=vuelo]"); time.sleep(0.4); p.click("#sim .sm-panel [data-a=volar]"); p.fase("vuela", 5)
    r = p.js("""const u = %s.u, F = await import('/static/plane/sim_fisica.js?v=1'), S0 = u.S, D = 57.3, R = { g: 0, q: 0, cab: [1e9, -1e9], alt: [1e9, -1e9], V: 0 }, e0 = u.E.t, h0 = u.E.alt, v0 = u.E.V; let g = u.S.inicio.gas;
      await new Promise((ok) => { const c = () => { if (u.S !== S0 || u.f !== 'vuela') return ok(); requestAnimationFrame(c); const e = u.E, t = e.t - e0, [fi, th] = F.euler(e.q), ail = Math.max(-1, Math.min(1, -1.2 * fi - 0.15 * e.w[0]));
        if (t < 0.6) window.__mueve({ thr: g, ail, ele: 0.35 }); else if (t < 6) window.__mueve({ thr: g, ail }); else window.__mueve({ thr: 1, ail, ele: Math.max(-1, Math.min(1, 0.06 * (h0 - e.alt) + 0.12 * e.vel[2] - 1.2 * th - 0.25 * e.w[1])) });
        if (t < 1.2) { R.g = Math.max(R.g, e.g); R.q = Math.max(R.q, e.w[1] * D); } if (t < 6) { R.cab = [Math.min(R.cab[0], th * D), Math.max(R.cab[1], th * D)]; R.alt = [Math.min(R.alt[0], e.alt - h0), Math.max(R.alt[1], e.alt - h0)]; } R.V = e.V * 3.6; if (t > 16) ok(); }; requestAnimationFrame(c); });
      return [+v0.toFixed(2), +R.g.toFixed(2), +R.q.toFixed(0), +(R.cab[1] - R.cab[0]).toFixed(0), +(R.alt[1] - R.alt[0]).toFixed(1), +R.V.toFixed(0), +u.Mo.ref.margen.toFixed(3), +u.Mo.masa.toFixed(3), u.f]""" % E)
    p.js("window.__mueve({}); return 1")
    if p.js(f"return {E}.f") == "vuela": p.click("#sim [data-a=pausar]"); time.sleep(0.3)
    p.js("document.querySelector('#sim .sm-panel [data-a=antes], #sim .sm-panel [data-a=taller]').click(); return 1"); time.sleep(0.5)
    return dict(zip(("V0", "g", "giro", "cabeceo", "altura", "Vmax", "margen", "kg", "f"), r))


def cambios(tipo):
    """se cambia la batería de sitio en el taller y el motor en «Equipo»: tiene que notarse volando, y en el sentido que toca"""
    p = P(f"{BASE}/avion", 1600, 900, lang=IDIOMA); n = tipo
    try:
        elige(p, tipo); p.click("[data-tab=sim]"); p.fase("antes", 120); a = pega(p)
        if p.js("return !!document.querySelector('#sim')"): p.js("window.simulador.cierra(); return 1")
        time.sleep(0.5); x = p.js("""const B = window.plane.balance(), d = window.plane.design(), s = await import('/static/plane/equipo_servos.js?v=1'); d.balanceLab = { battery: { x: B.bmax - B.xBest > 20 ? Math.round(Math.min(B.bmax, B.xBest + %s)) : Math.round(Math.max(B.bmin, B.xBest - 110)) } }; s.firmar(d, window.plane.method()); window.plane.load(d); return [B.xBest, d.balanceLab.battery.x]""" % os.environ.get("ATRAS", "110")); time.sleep(1); p.settle(600)
        p.click("[data-tab=sim]"); p.fase("antes", 120); t = p.js("return document.querySelector('[data-fila=equipo]').innerText"); p.foto(f"{n}_bateria_atras"); b = pega(p)
        at = x[1] > x[0]; q, r = (a, b) if at else (b, a); lleva = lambda z: (z["g"] - 1) / (z["V0"] / 10) ** 2 + z["giro"] / z["V0"] / 8      # cada uno sale a 1,4 veces SU mínima, que también cambia: se compara a igual velocidad (si ya suelta el ala, no pasa de ahí de «g»: se nota en lo que gira)
        di(r["margen"] < q["margen"] - 0.02 and lleva(r) > lleva(q), f"{n}: batería {abs(x[1] - x[0]):.0f} mm más {'atrás' if at else 'adelante'} en el taller: el mismo tirón lo levanta {'más' if at else 'menos'}", [a, b, t.split("\n")[1:-1]])
        if p.js("return !document.querySelector('#sim')"): p.click("[data-tab=sim]"); p.fase("antes", 60)
        p.click("#sim [data-a=equipo]"); time.sleep(0.5); p.foto(f"{n}_equipo"); r = p.js("const e = document.querySelector('.sm-dlg [data-k=x]'), v = +e.value; e.value = %s; e.dispatchEvent(new Event('input')); return [v, +e.value, document.querySelector('.sm-mg').innerText]" % ('e.min' if at else 'e.max')); p.click(".sm-dlg [data-ok]"); time.sleep(0.4); p.fase("antes", 60); m = p.js(f"return {E}.Mo.ref.margen"); di((m - b["margen"]) * (1 if at else -1) > 0.02, f"{n}: y con la barra de «Equipo» vuelve a su sitio", [round(m, 3), r])
        k = p.js("""document.querySelector('#sim [data-a=equipo]').click(); const s = () => document.querySelector('.sm-dlg [data-k=m]'), h = s(); if (!h) return null; const o = [...h.options], j = h.selectedIndex; let q = -1; for (let i = o.length - 1; i > j; i--) if (!/no va|n.t fit/.test(o[i].text)) { q = i; break; } if (q < 0) return null; h.selectedIndex = q; h.dispatchEvent(new Event('change')); return [o[j].text, o[q].text]"""); p.click(".sm-dlg [data-ok]"); time.sleep(0.5); p.fase("antes", 60)
        if k: c = pega(p); di(abs(c["Vmax"] - a["Vmax"]) > 2 or abs(c["kg"] - a["kg"]) > 0.02, f"{n}: otro motor, otra velocidad", [k, a["Vmax"], c["Vmax"], a["kg"], c["kg"]])
        p.pump(); di(not p.errors and not p.failed, f"{n}: cambios sin errores", (p.errors + p.failed)[:3])
    finally:
        p.close()


def teclas(tipo):
    """una persona con teclas: mira cuatro veces por segundo, aprieta y suelta. Despega, da la vuelta y vuelve; nada de ayudas"""
    P.radio = False; p = P(f"{BASE}/avion", 1600, 900, lang=IDIOMA); P.radio = True; n = tipo + " con teclas"; ab = set()
    K = {"L": ("ArrowLeft", "ArrowLeft"), "R": ("ArrowRight", "ArrowRight"), "D": ("ArrowDown", "ArrowDown"), "U": ("ArrowUp", "ArrowUp"), "W": ("KeyW", "w"), "S": ("KeyS", "s")}
    def pon(q):
        for k in list(ab - q): p.tecla(*K[k], False); ab.discard(k)
        for k in q - ab: p.tecla(*K[k]); ab.add(k)
    try:
        elige(p, tipo); p.click("[data-tab=sim]"); p.fase("antes", 120); emp = p.js(f"return {E}.empezar"); p.click("#sim .sm-panel [data-a=volar]"); p.fase("vuela", 5); time.sleep(0.4)
        if emp == "mano": p.tecla("Space", " "); time.sleep(0.1); p.tecla("Space", " ", False)
        t0 = time.time(); giro = 0; ant = None; maxfi = 0; h = 1e9; peor = 1e9; gas0 = None; vuelta = 0
        while time.time() - t0 < 75:
            e = p.js(f"const F = window.__F = window.__F || await import('/static/plane/sim_fisica.js?v=1'), e = {E}, x = F.euler(e.E.q); return [e.f, x[0] * 57.3, x[1] * 57.3, x[2] * 57.3, e.E.alt, e.E.V * 3.6, e.E.vel[2], e.E.pos[0], e.E.pos[1], e.m.thr, e.Mo.ref.vmin * 3.6, e.E.enSuelo, e.E.w[0] * 57.3]")
            if e[0] != "vuela": break
            _, fi, th, psi, alt, V, vz, N, X, thr, vm, suelo, pr = e; q = set()
            if ant is not None: d = (psi - ant + 180) % 360 - 180; giro += d
            ant = psi
            if suelo and time.time() - t0 < 15: q |= {"W"} if thr < 0.98 else set(); q |= {"D"} if V > 1.25 * vm else set()
            else:
                maxfi = max(maxfi, abs(fi)); sube = -vz; quiere = 0 if alt < 8 else 25 if abs(giro) < 340 else max(-20, min(20, -(psi) * 0.8))
                x = quiere - fi - 0.35 * pr; q |= {"R"} if x > 9 else {"L"} if x < -9 else set(); meta = max(-2, min(3, (22 - alt) * 0.4)); q |= {"D"} if sube < meta - 0.7 and V > 1.1 * vm else {"U"} if sube > meta + 0.9 else set(); q |= {"W"} if V < 1.35 * vm else {"S"} if V > 1.7 * vm else set()
                if alt > 8: peor = min(peor, alt)
            pon(q); time.sleep(0.12); 
            if abs(giro) > 340 and not vuelta: vuelta = time.time() - t0; p.foto(f"{tipo}_teclas")
            if vuelta and time.time() - t0 > vuelta + 8: break
        pon(set()); di(vuelta > 0 and e[0] == "vuela", f"{n}: despega y da la vuelta entera sin caerse", {"segundos": round(vuelta, 1), "más inclinado": round(maxfi), "lo más bajo": round(peor, 1)})
        # «Ya volando»: tocar el alerón no cambia el gas; un toque corto inclina poco
        p.js("window.simulador.ui.estado().u.el.querySelector('[data-a=pausar]').click(); return 1"); time.sleep(0.3); p.click("#sim [data-a=antes]"); time.sleep(0.4); p.click("#sim [data-seg=empezar] [data-v=vuelo]"); time.sleep(0.3); p.click("#sim .sm-panel [data-a=volar]"); time.sleep(0.5)
        g = f"const e = {E}.E, F = await import('/static/plane/sim_fisica.js?v=1'); return [e.gas, F.euler(e.q)[0] * 57.3]"; a = p.js(g); p.tecla("ArrowRight", "ArrowRight"); time.sleep(0.2); p.tecla("ArrowRight", "ArrowRight", False); time.sleep(0.35); b = p.js(g); p.tecla("ArrowRight", "ArrowRight"); time.sleep(0.7); p.tecla("ArrowRight", "ArrowRight", False); time.sleep(0.2); c = p.js(g)
        di(abs(b[0] - a[0]) < 0.02 and 2 < b[1] - a[1] < 30, f"{n}: un toque de flecha inclina un poco y no toca el gas", {"gas": [round(a[0], 2), round(b[0], 2)], "0,2 s": round(b[1] - a[1]), "0,7 s más": round(c[1] - b[1])})
        p.pump(); di(not p.errors and not p.failed, f"{n}: sin errores", (p.errors + p.failed)[:3])
    finally:
        p.close()


if __name__ == "__main__":
    urllib.request.urlopen(BASE + "/avion", timeout=20).read()
    que = os.environ.get("QUE", "radio").split(",")
    for t in TIPOS:
        for q, f in (("radio", radio), ("teclas", teclas), ("cambios", cambios)):
            if q not in que: continue
            try: f(t)
            except Exception as x: di(False, f"{t}: la prueba de {q} se cortó", repr(x)[:500])
    print(f"\n{hechas - len(mal)} de {hechas} bien" + (": MAL " + "; ".join(mal) if mal else "")); sys.exit(1 if mal else 0)
