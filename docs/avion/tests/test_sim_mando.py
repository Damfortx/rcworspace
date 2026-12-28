"""El control del simulador (sim_mando.js, sim_mando_ui.js) con mandos fingidos: navigator.getGamepads devuelve lo que diría un control de verdad.
Uso: python docs/avion/tests/test_sim_mando.py [http://127.0.0.1:8681] [carpeta para las fotos]
Casi todo va en una página vacía del mismo servidor (rápido y sin 3D); al final, lo mismo dentro de /avion."""
import json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ui_cdp import Page

URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8681"
OUT = sys.argv[2] if len(sys.argv) > 2 else None
LIG = "/static/plane/icons.js"
FALSO = """
if (location.pathname.endsWith('/icons.js')) window.plane = { ready: () => true };
window.__p = [];
navigator.getGamepads = () => { const o = [null, null, null, null]; for (const p of window.__p) o[p.index] = p; return o; };
window.F = {
  radio(i = 0, o = {}) { const p = { index: i, id: 'OpenTX Radiomaster TX16S Joystick (Vendor: 1209 Product: 4f54)', connected: true, mapping: '', axes: Array(8).fill(0), buttons: Array.from({ length: 24 }, () => ({ value: 0, pressed: false })), s: { ail: 0, ele: 0, rud: 0, thr: -1 }, sw: Array(4).fill(-1), clase: 'radio', ...o }; F.pon(p); __p = __p.filter((x) => x.index !== i).concat(p); return p; },
  consola(i = 0) { const p = { index: i, id: 'Xbox 360 Controller (STANDARD GAMEPAD Vendor: 045e Product: 028e)', connected: true, mapping: 'standard', axes: [0, 0, 0, 0], buttons: Array.from({ length: 17 }, () => ({ value: 0, pressed: false })), clase: 'consola' }; __p = __p.filter((x) => x.index !== i).concat(p); return p; },
  // s: la palanca de la persona, signos de EdgeTX: elevador hacia DELANTE = +, gas −1…1
  pon(p) { const s = p.s, r = p.ruido || 0, n = () => (Math.random() - 0.5) * r, c = p.mezcla === 'elevon' ? [(s.ail + s.ele) / 2, (s.ele - s.ail) / 2, s.thr, s.rud] : p.mezcla === 'uve' ? [s.ail, (s.ele + s.rud) / 2, s.thr, (s.ele - s.rud) / 2] : [s.ail, s.ele, s.thr, s.rud];
    const q = p.orden ? p.orden.map((k) => c[k]) : c.map((v, i) => v * ((p.signo || [])[i] || 1)); if (p.standard) { p.mapping = 'standard'; p.axes = [q[0] + n(), q[1] + n(), q[3] + n(), 0]; if (p.buttons.length !== 17) p.buttons = Array.from({ length: 17 }, () => ({ value: 0, pressed: false })); const g = p.recorta ? Math.max(0, q[2]) : (q[2] + 1) / 2; p.buttons[6] = { value: g, pressed: g > 0.1 }; }
    else p.axes = [...q.slice(0, 4).map((v) => v + n()), ...p.sw]; if (p.doble) p.axes[5] = p.axes[0]; },
  boton(p, i, v) { p.buttons[i] = { value: v, pressed: v > 0.5 }; },
  async mueve(p, k, a, ms = 160) { const de = p.s[k], n = Math.max(2, Math.round(ms / 16)); for (let i = 1; i <= n; i++) { p.s[k] = de + (a - de) * i / n; F.pon(p); await F.espera(16); } },
  espera: (ms) => new Promise((r) => setTimeout(r, ms)),
  async hasta(f, ms = 4000) { const t = performance.now(); while (performance.now() - t < ms) { if (await f()) return true; await F.espera(20); } return false; },
};
"""
mal, n = [], 0


def es(q, ok, x=""):
    global n
    n += 1
    print(("  bien  " if ok else "  MAL   ") + q + (f"  [{x}]" if x != "" else ""), flush=True)
    if not ok:
        mal.append(q)


pg = Page("about:blank", 1280, 860)
pg.ws.call("Page.addScriptToEvaluateOnNewDocument", source=FALSO)


def entra(donde=LIG, lang="es"):
    pg.goto(URL + donde + "?lang=" + lang + "&k=" + str(time.time()))
    if donde == LIG:
        pg.js("document.body.textContent = ''; document.head.insertAdjacentHTML('beforeend', '<meta name=viewport content=width=device-width,initial-scale=1>'); document.documentElement.lang = '" + lang + "'; await Promise.all(['home/tokens.css', 'plane.css', 'look.css'].map((x) => new Promise((r) => { const l = document.createElement('link'); l.rel = 'stylesheet'; l.href = '/static/plane/' + x; l.onload = l.onerror = r; document.head.append(l); })));")
    pg.js("window.M = await import('/static/plane/sim_mando.js?v=1'); window.UI = await import('/static/plane/sim_mando_ui.js?v=1'); window.L = () => { const r = M.lee(); return [r.ail, r.ele, r.rud, r.thr].map((v) => Math.round(v * 100) / 100); };")


def limpia(lang="es", donde=LIG):
    pg.js("try { localStorage.removeItem('mech3d.sim.mando') } catch (e) {}", raise_=False)
    entra(donde, lang)
    pg.js("localStorage.removeItem('mech3d.sim.mando');")


def foto(nom):
    if OUT:
        os.makedirs(OUT, exist_ok=True)
        pg.shot(os.path.join(OUT, nom + ".png"))


def boton(a, k=None):
    pg.click(f'.smd [data-a="{a}"]' + (f'[data-k="{k}"]' if k else ""))


def paso():
    return pg.js("const e = UI.montado() && document.querySelector('.asi .cuenta'); return e ? document.querySelector('.asi h3').textContent : null;")


def wizard(var, consola=False, mezcla=None, orden=("ail", "ele", "rud")):
    """La persona haciendo caso a la pantalla; var = nombre del mando fingido en la página"""
    boton("asi"); time.sleep(.15); boton("sigue"); time.sleep(.1)
    for k in orden:
        s = -1 if k == "ele" else 1                         # atrás = − en EdgeTX
        pg.js(f"await F.mueve({var}, '{k}', {s}); await F.espera(120); await F.mueve({var}, '{k}', 0); await F.espera(450);")
        if mezcla and k == mezcla:
            time.sleep(.1); foto("mezcla_" + mezcla); boton("mezsi"); time.sleep(.1)
    pg.js(f"await F.mueve({var}, 'thr', 1); await F.espera(950); await F.mueve({var}, 'thr', -1); await F.espera(850);")
    p = paso()
    pg.js(f"for (const k of ['ail','ele','rud']) {{ await F.mueve({var}, k, 1, 80); await F.mueve({var}, k, -1, 80); await F.mueve({var}, k, 0, 80); }} await F.mueve({var}, 'thr', 1, 80); await F.mueve({var}, 'thr', -1, 80); await F.espera(60);")
    return p


def prueba4(var, que):
    r = pg.js(f"""const o = []; for (const [k, v] of [['ail', 1], ['ail', -1], ['ele', -1], ['ele', 1], ['rud', 1], ['rud', -1], ['thr', 1], ['thr', 0]]) {{ {var}.s[k] = v; F.pon({var}); o.push(L()); {var}.s[k] = k === 'thr' ? -1 : 0; F.pon({var}); }} o.push(L()); return o;""")
    q = [[1, 0, 0, 0], [-1, 0, 0, 0], [0, 1, 0, 0], [0, -1, 0, 0], [0, 0, 1, 0], [0, 0, -1, 0], [0, 0, 0, 1], [0, 0, 0, .5], [0, 0, 0, 0]]
    ok = all(abs(a - b) <= .03 for x, y in zip(r, q) for a, b in zip(x, y))
    es(que, ok, "" if ok else json.dumps(r))


# --- 1 · sin control: la pantalla explica qué hacer y el teclado funciona
limpia()
pg.js("UI.abre(null, {});"); time.sleep(.3)
es("sin control: dice qué hacer", "Todavía no veo ningún control" in pg.js("return document.querySelector('#smd').innerText"))
foto("1_sin_control")
for a, b in (("keyDown", 1), ("keyUp", 0)):
    pg.ws.call("Input.dispatchKeyEvent", type=a, code="ArrowRight", key="ArrowRight", windowsVirtualKeyCode=39)
    time.sleep(.5)
    if b: es("teclado: a media pulsación aún no está a tope", .3 < pg.js("return L()[0]") < .85); time.sleep(1.1)      # un toque, un tercio; pulsada, llega al tope en algo más de 1 s
    es(f"teclado: flecha derecha {a}", abs(pg.js("return L()[0]") - b) < .02)
pg.ws.call("Input.dispatchKeyEvent", type="keyDown", code="KeyW", key="w", windowsVirtualKeyCode=87); time.sleep(.6)
pg.ws.call("Input.dispatchKeyEvent", type="keyUp", code="KeyW", key="w", windowsVirtualKeyCode=87)
g = pg.js("await F.espera(200); const a = L()[3]; await F.espera(300); return [a, L()[3]];")
es("teclado: el gas sube y se queda", g[0] > .25 and g[0] == g[1], g)

# --- 2 · enchufar la radio: se mueve sin configurar nada, y el paso a paso
pg.js("window.R = F.radio(0, { ruido: 0.004 });"); time.sleep(.3)
es("aparece la radio con su nombre", "Radiomaster TX16S" in pg.js("return document.querySelector('#smd').innerText"), pg.js("return M.lista()[0].nombre"))
prueba4("R", "radio AETR sin configurar: los cuatro mandos con su signo")
es("listo() avisa de que no está configurada", pg.js("return M.listo().avisos.includes('sin_configurar')"))
pg.js("R.s = { ail: .6, ele: -.5, rud: 0, thr: .2 }; F.pon(R);"); time.sleep(.2); foto("2_radio"); pg.js("R.s = { ail: 0, ele: 0, rud: 0, thr: -1 }; F.pon(R);")
boton("asi"); time.sleep(.2); foto("3_paso1"); boton("sigue"); time.sleep(.2); foto("4_paso2"); boton("noasi"); time.sleep(.1)
p = wizard("R"); es("paso a paso: llega a los círculos", p and "círculos" in p, p); foto("5_topes"); boton("sigue"); time.sleep(.2); foto("6_listo")
prueba4("R", "radio configurada paso a paso")
es("queda guardado y configurado", pg.js("return M.listo().ok && M.listo().configurado && !!JSON.parse(localStorage.getItem('mech3d.sim.mando')).mandos[R.id]"))

# --- 3 · interruptores
pg.js("document.querySelector('[data-d=ac]').open = true;"); time.sleep(.1)
boton("asig", "flap"); time.sleep(.1); foto("7_asignar")
pg.js("for (const v of [0, 1]) { R.sw[1] = v; F.pon(R); await F.espera(350); } await F.espera(1300);")
r = pg.js("const o = []; for (const v of [-1, 0, 1]) { R.sw[1] = v; F.pon(R); o.push(Math.round(M.lee().flap * 100) / 100); } R.sw[1] = -1; F.pon(R); return o;")
es("flaps en un interruptor de 3 posiciones (eje)", r == [0, .5, 1], r)
boton("asig", "tren"); pg.js("await F.espera(100); F.boton(R, 5, 1); await F.espera(1400);")
r = pg.js("const o = []; for (const v of [0, 1]) { F.boton(R, 5, v); o.push(M.lee().tren); } return o;"); es("tren en un interruptor (canal 14)", r == [0, 1], r)
boton("asig", "rec"); pg.js("await F.espera(100); F.boton(R, 6, 1); await F.espera(400); F.boton(R, 6, 0); F.boton(R, 7, 1); await F.espera(1400);")
r = pg.js("const o = []; for (const [a, b] of [[0, 0], [1, 0], [0, 1]]) { F.boton(R, 6, a); F.boton(R, 7, b); o.push(M.lee().rec); } F.boton(R, 7, 0); return [o, M.cfg().ac.rec.srcs];"); es("interruptor de 3 posiciones que llega como dos botones", r[1] == ["b6", "b7"] and r[0][0] == 0 and r[0][2] == 1, r)
boton("asig", "camara"); pg.js("await F.espera(100); F.boton(R, 9, 1); await F.espera(200); F.boton(R, 9, 0); await F.espera(1300);")
r = pg.js("const a = M.lee().camara; F.boton(R, 9, 1); const b = M.lee().camara; F.boton(R, 9, 0); return [a, b, M.lee().camara];"); es("cámara en un pulsador", r == [False, True, False], r)
boton("asig", "pausa"); pg.js("await F.espera(100); F.boton(R, 10, 1); await F.espera(1400);")
r = pg.js("const o = [M.lee().pausa]; for (const v of [0, 1]) { F.boton(R, 10, v); o.push(M.lee().pausa); await F.espera(220); o.push(M.lee().pausa); } return o;"); es("pausa en un interruptor que se queda: un toque por cambio", r == [False, True, False, True, False], r)
boton("asig", "reset"); pg.js("await F.espera(100); await F.mueve(R, 'ail', 1); await F.espera(100);"); es("una palanca de volar no se deja asignar a un botón", "palanca de volar" in pg.js("return document.querySelector('#q-ac').textContent")); pg.js("await F.mueve(R, 'ail', 0);"); boton("noasig")

# --- 4 · sensibilidad, invertir, copia
r = pg.js("M.pon((c) => { c.aj.ail.expo = .5; c.aj.ail.bajo = .6; c.aj.ele.trim = .1; }); R.s.ail = .5; F.pon(R); const a = L(); R.s.ail = 0; F.pon(R); return a;")
es("expo 50 % a media palanca = 0,31; trim 10 %", abs(r[0] - (.5 * .5 + .5 * .125)) < .02 and abs(r[1] - .1) < .02, r)
r = pg.js("M.pon((c) => { c.aj.ail.expo = 0; c.aj.ele.trim = 0; }); const t = M.exporta(); M.borra(); const s = M.cfg().hecho; const i = M.importa(t); return [s, i.ok, M.cfg().hecho, !!M.cfg().ac.flap, M.importa('{}').ok, M.importa('x').ok];"); es("copia: exportar, borrar, importar, y rechazar otra cosa", r == [False, True, True, True, False, False], r)
r = pg.js("M.invierte('ail'); R.s.ail = 1; F.pon(R); const a = L()[0]; M.invierte('ail'); const b = L()[0]; R.s.ail = 0; F.pon(R); return [a, b];"); es("al revés y otra vez", r == [-1, 1], r)
entra(); pg.js("window.R = F.radio(0);")
es("al volver a entrar, sigue configurado", pg.js("L(); return M.listo().configurado && !!M.cfg().ac.flap"))

# --- 5 · desenchufar en vuelo
r = pg.js("window.ev = []; M.on('desenchufa', (x) => ev.push('-' + x.nombre)); M.on('enchufa', (x) => ev.push('+' + x.nombre)); R.s.ail = 1; R.s.thr = 1; F.pon(R); M.lee(); __p = []; const a = M.lee(); __p = [R]; R.index = 2; const b = M.lee(); return [a.ok, a.fuente, a.ail, a.thr, b.ok, b.ail, ev.length];")
es("desenchufar: ok=false y todo a cero; al volver, sigue", r == [False, "perdido", 0, 0, True, 1, 2], r)
r = pg.js("__p = []; M.lee(); const x = F.consola(1); x.axes[2] = 1; const a = M.lee(); M.usa('teclado'); const b = M.lee(); __p = []; return [a.fuente, b.fuente, b.ok];"); es("otro control no se queda con el avión; seguir con teclas, si lo pides", r == ["perdido", "teclado", True], r)
pg.js("UI.abre(null, {}); __p = [F.radio(0)]; M.usa(0); await F.espera(200); __p = []; await F.espera(200);"); es("la pantalla lo dice", "Se desenchufó" in pg.js("return document.querySelector('#smd').innerText")); foto("8_desenchufado")

# --- 6 · radios raras: canales en otro orden y al revés, elevones, cola en V, canal repetido, y como mando de consola con el gas en un gatillo
for nom, op, mez, orden in (("canales en otro orden (TAER) y con ruido", "{ orden: [2, 0, 1, 3], ruido: .01 }", None, None), ("todos los canales al revés", "{ signo: [-1, -1, -1, -1] }", None, None), ("el alerón sale también por el canal 6", "{ doble: true }", None, None), ("elevones mezclados en la radio", "{ mezcla: 'elevon' }", "ele", None), ("cola en V mezclada en la radio", "{ mezcla: 'uve' }", "rud", None), ("la radio llega como mando, el gas por un gatillo", "{ standard: true }", None, None)):
    limpia(); pg.js(f"window.R = F.radio(0, {op}); UI.abre(null, {{}});"); time.sleep(.3)
    p = wizard("R", mezcla=mez); es(nom + ": termina", bool(p) and "círculos" in p, p); boton("sigue") if p else None; time.sleep(.15); prueba4("R", nom)
limpia(); pg.js("window.R = F.radio(0, { standard: true, recorta: true }); UI.abre(null, {});"); time.sleep(.2); p = wizard("R"); boton("sigue"); time.sleep(.1)
r = pg.js("const o = []; for (const v of [-1, 0, 1]) { R.s.thr = v; F.pon(R); o.push(L()[3]); } R.s.thr = -1; F.pon(R); return o;"); es("gas recortado a la mitad de arriba: llega de 0 a 1", r == [0, 0, 1], r)

# --- 7 · equivocarse: mover otra vez la misma palanca
limpia(); pg.js("window.R = F.radio(0); UI.abre(null, {});"); time.sleep(.2); boton("asi"); time.sleep(.1); boton("sigue"); time.sleep(.1)
pg.js("await F.mueve(R, 'ail', 1); await F.mueve(R, 'ail', 0); await F.espera(400); await F.mueve(R, 'ail', 1); await F.espera(100);")
es("repetir la palanca: lo dice y no la acepta", "ya es alerón" in pg.js("return document.querySelector('#q-av1').textContent") and "Elevador" in paso()); foto("9_repetida")
pg.js("await F.mueve(R, 'ail', 0); await F.espera(100); __p = []; await F.espera(100);"); es("desenchufar a mitad: lo dice", "No veo el control" in pg.js("return document.querySelector('#q-av1').textContent"))
pg.js("__p = [R]; await F.espera(100); await F.mueve(R, 'ele', -1); await F.mueve(R, 'ele', 0); await F.espera(400);"); es("…y sigue donde iba", "Timón" in (paso() or ""), paso()); boton("atras"); time.sleep(.1); es("atrás", "Elevador" in (paso() or ""), paso())

# --- 8 · mando de consola
limpia(); pg.js("window.C = F.consola(0); UI.abre(null, {}); C.buttons[1] = { value: 1, pressed: true }; await F.espera(100); C.buttons[1] = { value: 0, pressed: false }; await F.espera(100);")
r = pg.js("C.axes = [0, 0, 1, 0]; const a = L(); C.axes = [0, 0, 0, 1]; const b = L(); C.axes = [1, 0, 0, 0]; const c = L(); C.axes = [0, 0, 0.05, 0]; const d = L(); return [a, b, c, d];")
es("consola modo 2: derecha, atrás (abajo) y timón; el temblor del centro no cuenta", r == [[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 0]], r)
r = pg.js("C.axes = [0, -1, 0, 0]; await F.espera(500); const a = L()[3]; C.axes = [0, 0, 0, 0]; await F.espera(300); return [a, L()[3], M.listo().configurado];"); es("consola: el gas sube y se queda donde lo dejas", .2 < r[0] < .8 and abs(r[0] - r[1]) < .03 and r[2], r); foto("10_consola")
r = pg.js("M.ponModo(1); C.axes = [0, 1, 0, 0]; const a = L(); C.axes = [0, 0, 0, 0]; M.ponModo(2); return a.slice(0, 3);"); es("consola modo 1: el elevador pasa a la izquierda", r == [0, 1, 0], r)
r = pg.js("const o = [M.lee().flap]; for (let i = 0; i < 3; i++) { C.buttons[5] = { value: 1, pressed: true }; o.push(M.lee().flap); C.buttons[5] = { value: 0, pressed: false }; M.lee(); } return o;"); es("consola: los flaps van por pasos con RB", r == [0, .5, 1, 0], r)
boton("asi"); time.sleep(.1); boton("sigue"); time.sleep(.1)
pg.js("const m = async (i, v) => { C.axes[i] = v; await F.espera(150); C.axes[i] = 0; await F.espera(400); }; await m(2, 1); await m(3, 1); await m(0, 1); await m(1, -1);"); es("consola: el paso a paso entiende la palanca que vuelve sola", "círculos" in (paso() or ""), paso()); boton("sigue"); time.sleep(.1)
es("…y el gas se sigue sumando", pg.js("return M.cfg().f.thr.suma === true && M.cfg().hecho"))

# --- 9 · dos a la vez
limpia(); pg.js("window.C = F.consola(0); window.R = F.radio(1); UI.abre(null, {}); await F.espera(200);")
es("dos: sin mover nada, manda la radio", pg.js("return M.lista().find((x) => x.activo).clase") == "radio"); foto("11_dos")
r = pg.js("C.axes[2] = 1; M.lee(); const a = M.lee().nombre; C.axes[2] = 0; M.lee(); R.s.ail = 1; F.pon(R); M.lee(); const b = M.lee().nombre; R.s.ail = 0; F.pon(R); return [a, b];"); es("dos: manda el que se mueve primero y no cambia solo", r[0] == r[1] and "Xbox" in r[0], r)
time.sleep(.4); pg.click('.smd [data-a="usa"][data-i="1"]'); time.sleep(.1); es("dos: elegir la radio con un toque", "TX16S" in pg.js("return M.lee().nombre")); prueba4("R", "dos: la radio elegida manda")

r = pg.js("__p = [{ index: 0, id: 'Mouse passthrough (absolute) (Vendor: beef Product: dead)', connected: true, mapping: '', axes: [.9, -.7], buttons: [{ value: 1, pressed: true }] }]; M.usa(null); const a = [M.lista().length, M.lee().fuente]; window.R = F.radio(1); __p[0].axes = [-1, 1]; M.lee(); return [...a, M.lee().nombre];"); es("un ratón que Linux enseña como control no cuenta", r[:2] == [0, "teclado"] and "TX16S" in r[2], r)

# --- 10 · dedos, inglés y teléfono
limpia("en"); pg.size(812, 375, True)
pg.js("window.Q = UI.palancas(document.body); document.querySelector('.smd-pal').style.cssText = 'position:fixed;z-index:9999'; M.lee();")
b = pg.js("return ['L', 'R'].map((l) => { const b = document.querySelector('.smd-pal .' + l).getBoundingClientRect(); return [b.left + b.width / 2, b.top + b.height / 2, b.width]; });")
T = lambda k, pts: pg.ws.call("Input.dispatchTouchEvent", type=k, touchPoints=[{"x": x, "y": y, "id": i} for i, x, y in pts])
T("touchStart", [(0, b[0][0], b[0][1] - b[0][2] * .4), (1, b[1][0] + b[1][2] * .4, b[1][1])]); time.sleep(.1); r = pg.js("return [L(), M.lee().fuente]"); es("dos dedos a la vez: gas arriba y alerón a la derecha", r == [[1, 0, 0, 1], "dedos"], r); foto("12_dedos")
T("touchEnd", []); time.sleep(.1); r = pg.js("return L()"); es("al soltar: el alerón vuelve, el gas se queda", r == [0, 0, 0, 1], r); r = pg.js("M.toca('corta'); return L()"); es("cortar el gas", r == [0, 0, 0, 0], r); r = pg.js("M.gas(.6); return [L()[3], document.querySelector('.smd-pal .L i').style.transform]"); es("gas(0,6): lo dejan ahí y la palanca de la pantalla lo enseña", r[0] == .6 and "-" in r[1], r); pg.js("Q.quita();")
pg.size(375, 780, True); pg.js("window.R = F.radio(0); UI.abre(null, {}); await F.espera(200);"); foto("13_telefono")
r = pg.js("const e = document.querySelector('#smd'); return [e.scrollWidth <= e.clientWidth + 1, e.innerText];"); es("teléfono: nada se sale por los lados", r[0])
import re
sp = re.findall(r"\b(?:palanca|gas|alerón|elevador|timón|canales|avión|ninguno|interruptor)\b", r[1], re.I); es("en inglés no queda español", not sp, sp)
for d in ("ac", "se", "ca", "mo"):
    pg.js(f"document.querySelector('[data-d={d}]').open = true;")
time.sleep(.2); foto('13b_telefono_abierto'); r = pg.js("const e = document.querySelector('#smd'); return e.scrollWidth <= e.clientWidth + 1;"); es("teléfono, todo abierto: nada se sale", r)
pg.size(1280, 860); time.sleep(.2); foto("14_todo_abierto"); pg.js("document.querySelector('#smd').scrollTop = 900"); time.sleep(.2); foto("15_todo_abierto")
pg.js("document.querySelector('#smd').scrollTop = 0"); r = pg.js("let m = 9; for (let k = 0; k < 60; k++) { const t = performance.now(); for (let i = 0; i < 50; i++) M.lee(); m = Math.min(m, (performance.now() - t) / 50); } return m;"); es("lee() cuesta menos de 0,1 ms", r < .1, round(r, 4))
# --- 11 · dentro de la página de verdad
limpia(donde="/avion"); pg.js("window.R = F.radio(0); UI.abre(null, {});"); time.sleep(.4); es("en /avion: la pantalla sale encima de todo y ve la radio", pg.js("const e = document.elementFromPoint(300, 300); return !!e.closest('#smd') && document.querySelector('#smd').innerText.includes('TX16S')")); prueba4("R", "en /avion: los cuatro mandos"); foto("16_avion")
boton("cierra"); time.sleep(.2); es("cerrar", pg.js("return !document.querySelector('#smd') && !UI.montado()"))
if pg.js("return !!window.simulador"):
    pg.js("location.hash = '#sim-mando'; await F.hasta(() => document.querySelector('#smd'), 8000);"); es("/avion#sim-mando la abre", pg.js("return !!document.querySelector('#smd')"))
pg.pump(); e = [x for x in pg.errors if "sim_m" in x or "EXC" in x]; es("sin errores en la consola", not e, e[:3])
print(f"\n{n - len(mal)} de {n} bien" + ("" if not mal else "\nMAL: " + "; ".join(mal)))
pg.p.kill()
sys.exit(bool(mal))
