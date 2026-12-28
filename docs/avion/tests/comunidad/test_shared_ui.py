"""Prueba de la PÁGINA de la comunidad (shared.js) con Chrome sin ventana, con ratón y teclado de verdad.
Uso: python test_shared_ui.py [URL] [--shots CARPETA] [prueba…]     (no arranca ningún servidor; URL por defecto http://127.0.0.1:8176)
Pruebas: llegar · abrir · publicar · version · mias · fallos · ajeno · avanzado · pantallas · hecho · varios · persona · espera (ésta, con MECH3D_SHARED_APPROVE=1)
El servidor de pruebas arranca con MECH3D_TRUST_PROXY=1 (pagina_lab/srv.sh): cada navegador lleva otra dirección y no choca con el límite de 3 aviones por hora.
El servidor tiene que tener aviones dentro y el último, con el nombre «"><img src=x onerror=alert(1)>» metido a mano en el disco (pagina_lab/siembra.py lo hace)."""
import json
import os
import sys
import time

sys.dont_write_bytecode = True
for _d in (os.path.abspath(os.path.join(os.path.dirname(__file__), '../../../..', 'docs/avion/tests')), os.path.dirname(os.path.abspath(__file__)), os.path.dirname(os.path.dirname(os.path.abspath(__file__)))):      # (el último gana: el que va con este archivo)
    if os.path.exists(os.path.join(_d, "ui_cdp.py")):
        sys.path.insert(0, _d)
from ui_cdp import Page  # noqa: E402

args, SH = sys.argv[1:], None
if "--shots" in args:
    i = args.index("--shots")
    SH = args[i + 1]
    del args[i:i + 2]
    os.makedirs(SH, exist_ok=True)
URL = next((a for a in args if a.startswith("http")), "http://127.0.0.1:8176").rstrip("/")
WHAT = [a for a in args if not a.startswith("http")]
ok = bad = 0
p = None


def chk(c, msg):
    global ok, bad
    if c:
        ok += 1
    else:
        bad += 1
        print("  ✗", msg, flush=True)
    return bool(c)


def new(path="/workshop", w=390, h=844, lang=None, ui=None):
    """un navegador vacío"""
    global p
    if p:
        errors()
        p.close()
        p = None
    goto, Page.goto = Page.goto, lambda *_: None
    try:
        p = Page("", w, h, mobile=w < 700, lang=lang, ui=ui)
    finally:
        Page.goto = goto
    p.ws.call("Network.setExtraHTTPHeaders", headers={"X-Real-IP": ".".join(str(b) for b in os.urandom(4))})      # cada navegador, otra persona (el servidor de pruebas arranca con MECH3D_TRUST_PROXY=1)
    p.goto(URL + path)
    chk(p.wait("window.plane && window.plane.simple && window.shared && document.documentElement.classList.contains('s-ready')", 60), "la página no termina de cargar")
    time.sleep(.6)
    return p


def errors():
    p.pump()
    E = [e for e in p.errors if "favicon" not in e and "503" not in e and "422" not in e and "404" not in e and "429" not in e and "ERR_BLOCKED" not in e and "ERR_FAILED" not in e]
    chk(not E, f"errores en la consola: {E[:3]}")
    p.errors.clear()


def js(c):
    return p.js("return " + c)


def tap(sel, ms=350):
    p.reveal(sel)
    r = p.js(f"""const e = document.querySelector({json.dumps(sel)}); if (!e) return null; e.scrollIntoView({{ block: 'nearest' }}); await new Promise((r) => setTimeout(r, 60));
        const b = e.getBoundingClientRect(), x = b.left + b.width / 2, y = b.top + b.height / 2, t = document.elementFromPoint(x, y); return [x, y, !!t && (e === t || e.contains(t)), t && t.outerHTML.slice(0, 140)];""")
    if chk(r and r[2], f"no se puede tocar {sel}: {r}"):
        p.click_xy(r[0], r[1])
    time.sleep(ms / 1000)


def write(sel, text):
    p.js(f"const e = document.querySelector({json.dumps(sel)}); e.focus(); e.select();")
    p.ws.call("Input.insertText", text=text)


def shot(n):
    if SH:
        time.sleep(.35)
        p.shot(os.path.join(SH, n + ".png"))


def calm():
    """fuera la pregunta, la galería y el tamaño de la primera visita (se queda con el entrenador)"""
    quiet = 0
    p.wait("!!document.querySelector('dialog[open]')", 4)
    for _ in range(14):
        time.sleep(.35)
        quiet = 0 if p.js("const L = [...document.querySelectorAll('dialog[open]')]; L.forEach((d) => { d.dispatchEvent(new Event('cancel')); d.close(); }); return L.length") else quiet + 1
        if quiet == 3:
            break


def ready():
    p.wait("window.plane.ready()", 30)
    time.sleep(1.6)


CARDS = "document.querySelectorAll('#sh-page .sh-card[data-id] svg').length"
OPEN = "!document.querySelector('#sh-page').hidden"


def t_llegar():
    print("llegar", flush=True)
    new("/workshop#community")
    chk(p.wait(CARDS + " >= 6", 10), "un visitante nuevo en /#community no ve la lista")
    chk(js("!document.querySelector('dialog[open]')"), "la bienvenida sale encima de la lista")
    chk(js("location.hash === ''"), "la dirección se queda con #community")
    shot("llegar_comunidad")
    tap("#sh-tabs [data-tab=taller]", 900)
    chk(js("!(" + OPEN + ") && !!document.querySelector('.gal[open]')"), "al volver al taller, quien no tiene avión no ve la galería")
    chk(js("!document.querySelector('#view').inert"), "el taller se queda bloqueado")
    aid = js("fetch('/api/plane/shared').then((r) => r.json()).then((j) => j.items[1].id)")
    new("/p/" + aid)
    chk(p.wait("!/^#/.test(location.hash) && window.plane.live().assist.origin === '" + aid + "'", 20), "/p/<id> no abre ese avión")
    chk(js("!document.querySelector('dialog[open]')"), "en /p/<id> sale algo encima del avión")
    chk(p.wait("!!document.querySelector('.s-guest.sh-one')", 5) and js("!document.querySelector('.s-guest [data-s=mine]') && document.querySelector('.s-guest').offsetHeight < 64"), "quien llega por un enlace no ve de quién es, o le ofrecen volver a un avión que no tiene")
    shot("llegar_enlace")
    new("/workshop#a=aaaaaaaaaa")
    chk(p.wait("!!document.querySelector('#sh-ask[open]')", 10) and "no longer" in js("document.querySelector('#sh-ask').innerText"), "un avión que no existe no se explica")
    shot("llegar_no_esta")
    tap("#sh-ask .go", 500)
    chk(js(OPEN), "«Ver la comunidad» no abre la lista")


def t_abrir():
    print("abrir", flush=True)
    new(ui="simple")
    calm()
    p.js("window.plane.set('wing.root_chord', 193); window.plane.live().name = 'Mi Prueba'; window.plane.set('wing.span', 1040)")
    ready()
    mine = js("JSON.stringify(window.plane.design())")
    tap("#sh-tabs [data-tab=com]", 200)
    chk(p.wait(CARDS + " >= 6", 10), "no salen tarjetas")
    chk(js("document.querySelector('#simple').inert && document.querySelector('#view').inert"), "el taller de detrás se puede tocar")
    tap("#sh-page .sh-card[data-id]:nth-child(2)", 500)
    chk(js("!!document.querySelector('#sh-det[open]')"), "no se abre la ficha")
    p.js("history.back()")
    time.sleep(.5)
    chk(js("!document.querySelector('#sh-det') && " + OPEN), "«atrás» con la ficha abierta tiene que cerrar sólo la ficha")
    tap("#sh-page .sh-card[data-id]:nth-child(2)", 500)
    like = js("document.querySelector('#sh-det .bts button').innerText")
    tap("#sh-det .bts button", 500)
    chk(js("document.querySelector('#sh-det .bts button').disabled") and js("document.querySelector('#sh-det .bts button').innerText") != like, "«me gusta» no se marca")
    tap("#sh-det .x", 500)
    chk(js("!document.querySelector('#sh-det') && history.state.sh === 'com' && !history.state.d"), "cerrar la ficha con ✕ deja el historial mal")
    p.js("history.back()")
    time.sleep(.5)
    chk(js("!(" + OPEN + ") && location.pathname === '/workshop'"), "«atrás» no cierra la capa")
    tap("#sh-tabs [data-tab=com]", 400)
    p.wait(CARDS + " >= 6", 10)
    name = js("document.querySelector('#sh-page .sh-card[data-id]:nth-child(2) b').innerText")
    tap("#sh-page .sh-card[data-id]:nth-child(2)", 400)
    chk(js("document.querySelector('#sh-det .bts button').disabled"), "se puede dar «me gusta» dos veces")
    tap("#sh-det .go", 600)
    chk(p.wait("!!document.querySelector('.s-guest')", 15), "no sale la franja del avión de otra persona")
    chk(name in js("document.querySelector('.s-guest').innerText"), "la franja no dice qué avión es: " + str(js("document.querySelector('.s-guest') && document.querySelector('.s-guest').innerText")))
    chk(js("!(" + OPEN + ") && !history.state"), "la capa sigue abierta después de abrir")
    ready()
    shot("abrir_franja")
    # el segundo, seguido: el mío sigue siendo el mismo
    tap("#sh-tabs [data-tab=com]", 400)
    p.wait(CARDS + " >= 6", 10)
    tap("#sh-page .sh-card[data-id]:nth-child(3)", 400)
    tap("#sh-det .go", 600)
    p.wait("!!document.querySelector('.s-guest')", 15)
    ready()
    chk(js("Object.keys(JSON.parse(localStorage.getItem('mech3d.plane.saved') || '{}')).length") == 0, "mirar aviones llena «Mis aviones» de copias")
    tap(".s-guest [data-s=mine]", 800)
    ready()
    now = js("JSON.stringify(window.plane.design())")
    chk(now == mine, "al volver, mi avión no es idéntico")
    if now != mine:
        a, b = json.loads(mine), json.loads(now)
        print("    cambia:", [k for k in {*a, *b} if a.get(k) != b.get(k)])
    # un avión ajeno con cambios míos no se pierde al abrir otro
    for n in (2, 3):
        tap("#sh-tabs [data-tab=com]", 400)
        p.wait(CARDS + " >= 6", 10)
        tap(f"#sh-page .sh-card[data-id]:nth-child({n})", 400)
        tap("#sh-det .go", 600)
        p.wait("!!document.querySelector('.s-guest')", 15)
        ready()
        if n == 2:
            p.js("window.plane.set('wing.span', Math.round(window.plane.live().wing.span * 1.05))")
            ready()
    chk(js("Object.keys(JSON.parse(localStorage.getItem('mech3d.plane.saved') || '{}')).length") == 1, "los cambios hechos a un avión ajeno se pierden al abrir otro")


def t_publicar():
    print("publicar", flush=True)
    new(ui="simple", w=360, h=640)
    calm()
    p.js("window.plane.chooseType('biplane'); window.plane.set('wing.span', 1010)")
    ready()
    tap("#bar .mbtn", 300)
    shot("publicar_menu")
    tap("#sh-menu", 500)
    chk(js("document.querySelector('#sh-pub[open]') && document.querySelector('#sh-pub input[name=plane]').value.length > 2"), "la ventana no propone un nombre")
    chk(not js("/avi[oó]n|biplano/i.test(document.querySelector('#sh-pub').innerText + document.querySelector('#sh-pub input').value)"), "en inglés se propone un nombre en español")
    shot("publicar_ventana")
    write("#sh-pub input[name=plane]", "www.spam.com")
    write("#sh-pub input[name=nick]", "Tester")
    p.js("document.querySelector('#sh-pub [value=making]').click()")
    chk(js("/Tester/.test(document.querySelector('#sh-pub .sh-card').innerText) && /In progress/.test(document.querySelector('#sh-pub .sh-card').innerText)"), "la tarjeta de muestra no cambia al escribir")
    tap("#sh-pub .go", 900)
    chk(js("/can't be published/.test(document.querySelector('#sh-pub .err').innerText) && document.querySelector('#sh-pub input').value === 'www.spam.com' && document.querySelector('#sh-pub input[name=nick]').value === 'Tester'"), "un nombre vetado no se explica, o se borra lo escrito")
    shot("publicar_vetado")
    write("#sh-pub input[name=plane]", f"Test Bipe {int(time.time()) % 100000}")
    name = js("document.querySelector('#sh-pub input').value")
    tap("#sh-pub .go", 1200)
    chk(js("/Published/.test(document.querySelector('#sh-pub h2').innerText)"), "no se publica: " + str(js("document.querySelector('#sh-pub').innerText.slice(0,300)")))
    shot("publicar_hecho")
    tap("#sh-pub .bts .go", 1200)
    chk(js("document.querySelector('#sh-det h2') && document.querySelector('#sh-det h2').innerText") == name, "«Verlo» no enseña el avión")
    chk(js("![...document.querySelectorAll('#sh-det button')].some((b) => /Report|Like/.test(b.innerText))"), "a su autor le sale «Reportar» su propio avión")
    p.js("document.querySelector('#sh-det').close()")
    time.sleep(.6)
    chk(js(f"[...document.querySelectorAll('#sh-page .sh-card b')].some((b) => b.innerText === {json.dumps(name)})"), "no aparece en la lista")
    chk(js("Object.values(JSON.parse(localStorage.getItem('mech3d.plane.shared.mine')))[0].key.length > 15"), "no se guarda la llave")
    return name


def t_version():
    print("version (de otro, mi versión, publicarla)", flush=True)
    new(ui="simple", w=1366, h=768)
    calm()
    p.js("window.plane.set('wing.span', 1030)")
    ready()
    tap("#sh-tabs [data-tab=com]", 300)
    p.wait(CARDS + " >= 6", 10)
    n = js("[...document.querySelectorAll('#sh-page .sh-card[data-id]')].findIndex((e) => /Plane 2/.test(e.innerText)) + 1")
    name = js(f"document.querySelector('#sh-page .sh-card[data-id]:nth-child({n}) b').innerText")
    tap(f"#sh-page .sh-card[data-id]:nth-child({n})", 400)
    shot("version_ficha_pc")
    tap("#sh-det .go", 600)
    p.wait("!!document.querySelector('.s-guest')", 15)
    ready()
    tap(".s-guest [data-s=keep]", 600)
    chk(js("!document.querySelector('.s-guest')"), "«Hacer mi versión» no quita la franja")
    chk(js("Object.keys(JSON.parse(localStorage.getItem('mech3d.plane.saved') || '{}')).length") == 1, "«Hacer mi versión» no guarda el mío")
    p.js("window.plane.set('wing.span', Math.round(window.plane.live().wing.span * 1.03))")
    ready()
    p.js("window.shared.publish()")
    time.sleep(.5)
    write("#sh-pub input[name=plane]", f"My version {int(time.time()) % 100000}")
    tap("#sh-pub .go", 1200)
    tap("#sh-pub .bts .go", 1200)
    chk(name in (js("document.querySelector('#sh-det').innerText") or "") and "Based on" in js("document.querySelector('#sh-det').innerText"), "no recuerda de cuál salió: " + str(js("document.querySelector('#sh-det') && document.querySelector('#sh-det').innerText")))
    shot("version_based")
    tap("#sh-det .sh-lk", 900)
    chk(js("document.querySelector('#sh-det h2').innerText") == name, "el enlace al original no lo abre")


def t_mias():
    print("mis aviones", flush=True)
    new(ui="simple", w=390, h=844, lang="es")
    calm()
    p.js("window.plane.set('wing.span', 1060)")
    ready()
    tap("#sh-tabs [data-tab=mine]", 500)
    tap("#sh-page .sh-row .bt button", 600)
    chk(js("Object.keys(JSON.parse(localStorage.getItem('mech3d.plane.saved') || '{}')).length") == 1, "«Guardar» no guarda")
    chk(js("document.querySelectorAll('#sh-page .sh-row').length") == 1 and js("document.querySelector('#sh-page .sh-row .bt').innerText").split() == ["Abrir", "Publicar"] and js("!!document.querySelector('#sh-page .sh-row .bt button[aria-label^=Borrar] .ic')"), "el que está abierto y guardado sale repetido")
    chk(js("document.querySelectorAll('#saved-list .srow').length") == 1, "el menú ☰ no se entera")
    p.js("window.plane.set('wing.span', 1200)")                       # cambia el del taller: al abrir el guardado, éste se guarda solo
    ready()
    p.js("document.querySelector('#sh-tabs [data-tab=taller]').click()")
    time.sleep(.5)
    tap("#sh-tabs [data-tab=mine]", 500)
    p.js("document.querySelectorAll('#sh-page .sh-row')[1].querySelector('.bt button').click()")
    time.sleep(.8)
    ready()
    chk(js("window.plane.live().wing.span") == 1060, "«Abrir» no abre el guardado")
    chk(js("Object.values(JSON.parse(localStorage.getItem('mech3d.plane.saved'))).map((x) => x.design.wing.span).sort().join()") == "1060,1200", "al abrir uno guardado se pierde el que estaba")
    p.js("window.shared.publish()")
    time.sleep(.5)
    write("#sh-pub input[name=plane]", f"Gaviota {int(time.time()) % 100000}")
    tap("#sh-pub .go", 1200)
    chk("Publicado" in js("document.querySelector('#sh-pub').innerText"), "no se publica: " + js("document.querySelector('#sh-pub').innerText")[:300])
    p.js("document.querySelector('#sh-pub').close()")
    tap("#sh-tabs [data-tab=mine]", 900)
    chk(p.wait("!!document.querySelector('.sh-row.pub select')", 5), "no sale en «Publicados por ti»")
    shot("mias_es")
    p.js("const s = document.querySelector('.sh-row.pub select'); s.scrollIntoView(); s.value = 'flew'; s.dispatchEvent(new Event('change', { bubbles: true }))")
    time.sleep(.7)
    aid = js("Object.keys(JSON.parse(localStorage.getItem('mech3d.plane.shared.mine')))[0]")
    chk(js(f"fetch('/api/plane/shared/{aid}', {{ cache: 'no-store' }}).then((r) => r.json()).then((j) => j.state)") == "flew", "el estado no cambia en el servidor")
    p.js("[...document.querySelectorAll('.sh-row.pub button')].pop().click()")
    time.sleep(.4)
    chk("No se puede deshacer" in js("document.querySelector('#sh-ask').innerText"), "quitar no pregunta antes")
    shot("mias_quitar")
    tap("#sh-ask .go", 900)
    chk(js(f"fetch('/api/plane/shared/{aid}', {{ cache: 'no-store' }}).then((r) => r.status)") == 404 and js("!document.querySelector('.sh-row.pub')"), "«Quitar» no lo quita")


def t_fallos():
    print("fallos", flush=True)
    new(ui="simple")
    calm()
    p.ws.call("Network.setBlockedURLs", urls=["*/api/plane/shared*"])
    tap("#sh-tabs [data-tab=com]", 1500)
    chk("Couldn't load the community" in js("document.querySelector('#sh-page').innerText"), "sin conexión no se explica")
    shot("fallo_lista")
    tap(".sh-bar .go", 500)
    write("#sh-pub input[name=plane]", "No line today")
    tap("#sh-pub .go", 900)
    chk("No connection. Try again." in js("document.querySelector('#sh-pub .err').innerText") and js("document.querySelector('#sh-pub input').value") == "No line today", "publicar sin conexión: no se explica o se pierde lo escrito")
    p.js("document.querySelector('#sh-pub').close()")
    p.ws.call("Network.setBlockedURLs", urls=[])
    tap(".sh-say .go", 300)
    chk(p.wait(CARDS + " >= 6", 10), "«Reintentar» no carga la lista")
    p.js("const s = document.querySelectorAll('.sh-bar select')[1]; s.value = 'm:foamboard'; s.dispatchEvent(new Event('change'))")
    p.wait("!document.querySelector('.sh-card.ph')", 8)
    chk(js("((L) => L.length > 0 && L.every((c) => { const m = c.querySelector('.sh-ft .sh-m'); return !!m.querySelector('.ic') && /foam/i.test(m.title || m.dataset.tip || ''); }))([...document.querySelectorAll('.sh-card[data-id]')])"), "el filtro no filtra")
    p.js("window.fetch = ((f) => (u, o) => (String(u).startsWith('/api/plane/shared?') ? Promise.resolve(new Response('{\"items\":[],\"page\":0,\"more\":false,\"total\":0}')) : f(u, o)))(window.fetch); const s = document.querySelectorAll('.sh-bar select')[1]; s.value = 's:flew'; s.dispatchEvent(new Event('change'))")
    time.sleep(.5)
    chk("No airplanes with that filter" in js("document.querySelector('#sh-page').innerText"), "filtro sin resultados")
    tap(".sh-say .go", 600)
    chk("Be the first" in js("document.querySelector('#sh-page').innerText") and js("!!document.querySelector('.sh-say .sh-card svg')"), "la comunidad vacía no invita")
    shot("vacia")


def t_ajeno():
    print("texto ajeno", flush=True)
    new("/workshop#community")
    p.wait(CARDS + " >= 6", 10)
    p.js("window.__al = 0; window.alert = () => { window.__al++; }")
    n = js("[...document.querySelectorAll('.sh-card[data-id]')].findIndex((e) => e.innerText.includes('onerror')) + 1")
    chk(n > 0, "no está el avión con HTML en el nombre (siembra.py)")
    chk(js("document.querySelectorAll('#sh-page img, #sh-page b b').length") == 0, "el nombre de otra persona se pintó como HTML")
    tap(f".sh-card[data-id]:nth-child({n})", 500)
    chk(js("document.querySelectorAll('#sh-det img').length") == 0 and "onerror" in js("document.querySelector('#sh-det h2').innerText"), "en la ficha el nombre se pintó como HTML")
    shot("ajeno_ficha")
    tap("#sh-det .bts button:nth-child(3)", 300)
    chk(js("!document.querySelector('.sh-why').hidden"), "«Reportar» no pregunta por qué")
    shot("ajeno_reportar")
    tap(".sh-why .bts button", 700)
    chk("Report sent" in js("document.querySelector('.sh-why').innerText") and js("document.querySelector('#sh-det .bts button:nth-child(3)').disabled"), "reportar no dice que se envió o deja repetir")
    tap("#sh-det .go", 800)
    ready()
    chk(js("document.querySelectorAll('#simple img').length === 0 && window.__al === 0"), "se ejecutó algo del nombre")
    # con avión propio delante, la franja también enseña el nombre como texto
    p.js("window.plane.set('wing.span', 1000)")
    chk(js("(() => { const d = document.createElement('div'); d.innerHTML = window.shared.strip(); return d.querySelectorAll('img').length; })()") == 0, "la franja pinta HTML ajeno")


def t_avanzado():
    print("avanzado", flush=True)
    new(ui="full", w=390, h=844, lang="es")
    calm()
    p.js("window.plane.set('wing.span', 1050)")
    ready()
    tap("#sh-tabs [data-tab=com]", 400)
    chk(p.wait(CARDS + " >= 6", 10), "en Avanzado y móvil no se abre")
    chk(js("getComputedStyle(document.querySelector('#sh-tabs')).display !== 'none'"), "dentro no están las tres pestañas")
    shot("avanzado_lista_es")
    for n in (2, 3, 4):
        if n > 2:
            tap("#sh-tabs [data-tab=com]", 400)
            p.wait(CARDS + " >= 6", 10)
        tap(f"#sh-page .sh-card[data-id]:nth-child({n})", 400)
        tap("#sh-det .go", 800)
        ready()
    S = js("Object.values(JSON.parse(localStorage.getItem('mech3d.plane.saved') || '{}')).map((x) => x.design.wing.span)")
    chk(S == [1050], f"en Avanzado tiene que quedar guardado sólo el mío: {S}")
    tap("#sh-tabs [data-tab=com]", 400)
    tap("#ui-sw [data-ui=simple]", 900)
    chk(js("!(" + OPEN + ") && document.documentElement.classList.contains('simple')"), "el interruptor no vuelve al taller")
    p.js("window.plane.simple.ui('full')")
    time.sleep(.3)
    p.js("document.querySelector('#sh-tabs [data-tab=com]').click()")
    time.sleep(.6)
    before = js("JSON.stringify(window.plane.design())")
    for k in ("c", "Delete", "3"):
        p.key(k)
    p.key("z", mods=2)
    chk(js("JSON.stringify(window.plane.design())") == before, "las teclas llegan al taller de detrás")
    p.key("Escape")
    time.sleep(.6)
    chk(js("!(" + OPEN + ")"), "Esc no cierra la capa")


def t_pantallas():
    print("pantallas (captura y nada cortado)", flush=True)
    small = """const out = []; for (const e of document.querySelectorAll(ROOT + ' button,' + ROOT + ' select,' + ROOT + ' input')) { if (!e.getClientRects().length || e.type === 'radio' || e.classList.contains('hp')) continue; const b = e.getBoundingClientRect(); if (b.right > innerWidth + 1 || b.left < -1) out.push('fuera ' + e.innerText.slice(0, 20)); if (b.height < 43.5) out.push('bajo ' + Math.round(b.height) + ' ' + e.innerText.slice(0, 20)); if (e.tagName === 'BUTTON' && !e.matches('.sh-card') && e.scrollWidth > e.clientWidth + 1) out.push('cortado ' + e.innerText.slice(0, 20)); }
        if (document.querySelector(ROOT).scrollWidth > document.querySelector(ROOT).clientWidth + 1) out.push('se desliza de lado'); return out;"""
    new(ui="simple", w=360, h=640)
    calm()
    p.js("window.plane.set('wing.span', 1070)")
    ready()
    p.js("document.querySelector('#f-save').click()")
    for l in ("en", "es"):
        p.js(f"await window.i18n.set('{l}')")
        for w, h in ((360, 640), (390, 844), (844, 390), (1366, 768)):
            p.size(w, h, w < 900)
            time.sleep(.4)
            p.js("document.querySelector('#sh-tabs [data-tab=com]').click()")
            p.wait(CARDS + " >= 6", 10)
            chk(js("new RegExp(document.documentElement.lang === 'es' ? 'Nuevos' : 'Newest').test(document.querySelector('.sh-bar').innerText)"), f"idioma equivocado {l}")
            shot(f"com_{l}_{w}")
            r = p.js(small.replace("ROOT", "'#sh-page'"))
            chk(not r, f"lista {l} {w}: {r}")
            p.js("document.querySelector('.sh-card[data-id]:nth-child(2)').click()")
            time.sleep(.45)
            shot(f"ficha_{l}_{w}")
            r = p.js(small.replace("ROOT", "'#sh-det'"))
            chk(not r, f"ficha {l} {w}: {r}")
            p.js("document.querySelector('#sh-det').close()")
            time.sleep(.4)
            p.js("document.querySelector('.sh-bar .go').click()")
            time.sleep(.45)
            shot(f"pub_{l}_{w}")
            r = p.js(small.replace("ROOT", "'#sh-pub'"))
            chk(not r, f"publicar {l} {w}: {r}")
            p.js("document.querySelector('#sh-pub').close(); document.querySelector('#sh-tabs [data-tab=mine]').click()")
            time.sleep(.4)
            shot(f"mias_{l}_{w}")
            r = p.js(small.replace("ROOT", "'#sh-page'"))
            chk(not r, f"mis aviones {l} {w}: {r}")
            p.js("document.querySelector('#sh-tabs [data-tab=taller]').click()")
            time.sleep(.3)


def t_hecho():
    print("hecho (un avión de la galería publicado sin cambios sigue usando el resultado ya calculado)", flush=True)
    ask = "performance.getEntriesByType('resource').filter((e) => /\\/r\\//.test(e.name)).length"
    new(ui="simple")
    calm()
    p.js("window.plane.method('print3d'); window.plane.chooseType('biplane')")
    ready()
    p.js("await window.plane.build()")
    if not chk(js(ask) > 0, "ni siquiera en el original se usa /r/: la prueba no vale"):
        return
    name0 = js("window.plane.design().name")
    p.js("window.shared.publish()")
    time.sleep(.5)
    tap("#sh-pub .go", 1200)
    aid = js("Object.keys(JSON.parse(localStorage.getItem('mech3d.plane.shared.mine') || '{}'))[0]")
    chk(aid, "no se publica: " + js("document.querySelector('#sh-pub').innerText")[:300])
    new("/p/" + str(aid))
    ready()
    chk(js("window.plane.live().assist.origin") == aid, "no recuerda su origen")
    chk(js("window.plane.design().name") == name0, "el nombre no vuelve al del taller (los ZIP ya hechos llevan el nombre)")
    n = js(ask)
    p.js("await window.plane.build()")
    chk(js(ask) > n, "abierto desde la comunidad ya no usa /r/: se recalcula entero")


def t_varios():
    print("varios: recargar, idioma con la lista abierta, dibujo que colgó la página, avión oculto", flush=True)
    new(ui="simple", w=1366, h=768)
    calm()
    tap("#sh-tabs [data-tab=com]", 300)
    p.wait(CARDS + " >= 6", 10)
    tap(".langsw [data-l=es]", 900)
    chk(js("/Nuevos/.test(document.querySelector('.sh-bar').innerText) && /Comunidad/.test(document.querySelector('#sh-tabs').innerText)"), "con la lista abierta no cambia de idioma")
    aid = js("document.querySelector('.sh-card[data-id]').dataset.id")
    p.js(f"localStorage.setItem('mech3d.plane.shared.draw', JSON.stringify('{aid}'))")
    p.ws.call("Page.reload")
    time.sleep(1)
    chk(p.wait("window.shared && " + CARDS + " >= 6", 60), "al recargar con la lista abierta no vuelve a salir")
    time.sleep(.5)
    chk(js(f"!document.querySelector('.sh-card[data-id=\"{aid}\"] .sh-sil svg:not(.ic)') && !!document.querySelector('.sh-card[data-id]:not([data-id=\"{aid}\"]) .sh-sil svg:not(.ic)') && localStorage.getItem('mech3d.plane.shared.draw') === null"), "se vuelve a dibujar el diseño que dejó la página colgada")
    p.js("history.back()")
    time.sleep(.6)
    chk(js("!(" + OPEN + ")"), "«atrás» después de recargar no cierra la capa")
    p.js("location.hash = '#mine'")
    time.sleep(.8)
    chk(js(OPEN + " && location.hash === ''"), "#mine con la página ya abierta no hace nada")
    p.js("document.querySelector('#sh-tabs [data-tab=taller]').click()")
    time.sleep(.6)
    p.js(f"location.hash = '#a={aid}'")
    chk(p.wait(f"window.plane.live().assist && window.plane.live().assist.origin === '{aid}'", 15), "#a= con la página ya abierta no abre el avión")


def t_persona():
    print("persona (nombre sin traducir, publicar lo de otro, volver sin perder nada, avisos que no tapan)", flush=True)
    new(ui="simple", w=360, h=640)                                       # en inglés
    calm()
    es = "El Halcón de la Abuela"
    p.js(f"const e = document.querySelector('#d-name'); e.value = {json.dumps(es)}; e.dispatchEvent(new Event('input', {{ bubbles: true }})); window.plane.set('wing.span', 1040)")
    ready()
    chk(js("document.querySelector('.s-plane b').innerText") == es, "el nombre que escribió alguien se traduce a trozos: " + str(js("document.querySelector('.s-plane b').innerText")))
    tap("#sh-tabs [data-tab=com]", 300)
    p.wait(CARDS + " >= 6", 10)
    n = js("[...document.querySelectorAll('#sh-page .sh-card[data-id]')].findIndex((e) => /Plane \\d/.test(e.innerText)) + 1")
    tap(f"#sh-page .sh-card[data-id]:nth-child({n})", 400)
    tap("#sh-det .go", 600)
    p.wait("!!document.querySelector('.s-guest')", 15)
    ready()
    p.js("window.shared.publish()")
    time.sleep(.5)
    chk(js("!document.querySelector('#sh-pub') && !!document.querySelector('#sh-ask[open]')"), "deja publicar el avión de otra persona sin tocarlo")
    p.js("document.querySelector('#sh-ask').close()")
    tap("#sh-tabs [data-tab=mine]", 600)
    t = js("document.querySelector('#sh-page').innerText")
    chk(es in t and "Back to mine" in t and "Make my version" in t, "en Mis aviones no se ve el mío mientras miro el de otro: " + t[:300])
    shot("persona_mias")
    tap("#sh-tabs [data-tab=taller]", 500)
    p.js("window.plane.set('wing.span', window.plane.live().wing.span + 10)")       # le cambio algo al de otro y vuelvo al mío
    ready()
    tap(".s-guest [data-s=mine]", 500)
    over = """(() => { const a = document.querySelector('#toasts .toast'); if (!a) return 'sin aviso'; const b = a.getBoundingClientRect(); return [...document.querySelectorAll('button,input,select,a')].filter((e) => { if (e.closest('#toasts') || !e.getClientRects().length) return false; const r = e.getBoundingClientRect(); return r.left < b.right && r.right > b.left && r.top < b.bottom && r.bottom > b.top && e.checkVisibility({ visibilityProperty: true }); }).map((e) => e.innerText || e.id).join('|'); })()"""
    chk(js(over) == "", "el aviso tapa algo en el taller: " + str(js(over)))
    chk(js("window.plane.design().wing.span") == 1040 and js("Object.keys(JSON.parse(localStorage.getItem('mech3d.plane.saved') || '{}')).length") == 1, "al volver al mío se pierde mi versión del otro")
    tap("#sh-tabs [data-tab=mine]", 500)
    chk(js("(() => { const g = document.querySelector('#sh-page'), b = document.querySelector('#toasts .toast').getBoundingClientRect(), r = g.getBoundingClientRect(); return r.bottom - parseFloat(getComputedStyle(g).borderBottomWidth) <= b.top; })()"), "el aviso tapa la lista de Mis aviones")
    shot("persona_aviso")
    tap("#sh-tabs [data-tab=com]", 900)
    name = f"Fresh {int(time.time()) % 100000}"
    tap("#sh-page .sh-bar .go", 500)
    write("#sh-pub input[name=plane]", "www.mi-sitio.com")
    tap("#sh-pub .go", 900)
    chk(js("!!document.querySelector('#sh-pub input[name=plane]').closest('label').querySelector('.err').innerText"), "el error no sale junto a su casilla")
    write("#sh-pub input[name=plane]", name)
    tap("#sh-pub .go", 1300)
    tap("#sh-pub .bts .go", 1300)
    tap("#sh-det .x", 700)
    chk(js(f"[...document.querySelectorAll('#sh-page .sh-card b')].some((b) => b.innerText === '{name}')"), "lo que acabo de publicar no sale en la lista")


def t_espera():
    print("espera (sólo con MECH3D_SHARED_APPROVE=1)", flush=True)
    new(ui="simple", lang="es")
    calm()
    p.js("window.plane.set('wing.span', 1110)")
    ready()
    p.js("window.shared.publish()")
    time.sleep(.5)
    tap("#sh-pub .go", 1200)
    chk("Sale después de la revisión" in js("document.querySelector('#sh-pub').innerText") and js("document.querySelectorAll('#sh-pub .bts button').length") == 1, "no dice que hay que esperar")
    shot("espera_hecho")
    p.js("document.querySelector('#sh-pub').close()")
    tap("#sh-tabs [data-tab=mine]", 900)
    chk("Esperando revisión" in js("document.querySelector('.sh-row.pub').innerText") and "Copiar enlace" not in js("document.querySelector('.sh-row.pub').innerText"), "en Mis aviones no se ve que espera")
    shot("espera_mias")


ALL = {"hecho": t_hecho, "varios": t_varios, "persona": t_persona, "llegar": t_llegar, "abrir": t_abrir, "publicar": t_publicar, "version": t_version, "mias": t_mias, "fallos": t_fallos, "ajeno": t_ajeno, "avanzado": t_avanzado, "pantallas": t_pantallas}
try:
    for k in WHAT or ALL:                                   # (espera, sólo si se pide)
        try:
            (t_espera if k == "espera" else ALL[k])()
        except Exception as e:  # noqa: BLE001
            chk(False, f"{k}: {type(e).__name__}: {str(e)[:500]}")
    if p:
        errors()
finally:
    if p:
        p.close()
print(f"{ok} bien, {bad} mal")
sys.exit(1 if bad else 0)
