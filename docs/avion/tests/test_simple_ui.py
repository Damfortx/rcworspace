"""Prueba del modo Sencillo (simple.js, simple.css, share.js) con Chrome sin ventana, como un visitante nuevo.
Uso: python3 docs/avion/tests/test_simple_ui.py [URL] [--shots CARPETA] [prueba…]     (por defecto http://127.0.0.1:8145/avion y todas; no arranca ningún servidor)
Pruebas: enlaces (sin navegador) · impresora foamboard balsa · inicio atras bajar · interruptor compartir ajeno · pantallas · ingles
Cada una abre su Chrome y tarda alrededor de un minuto. Sale con error si algo falla."""
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from ui_cdp import Page  # noqa: E402

args = sys.argv[1:]
SH = None
if "--shots" in args:
    i = args.index("--shots")
    SH = args[i + 1]
    del args[i:i + 2]
    os.makedirs(SH, exist_ok=True)
URL = next((a for a in args if a.startswith("http")), "http://127.0.0.1:8145/avion")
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


def page(w=1280, h=720, lang="es", url=URL):
    """un visitante nuevo: navegador vacío, sin elegir modo"""
    global p
    if p:
        p.close()
    p = Page(url, w, h, mobile=w < 700, lang=lang, ui=None)
    chk(p.wait("window.plane && window.plane.simple && document.documentElement.classList.contains('s-ready')", 90), "la página no termina de cargar")
    settle()
    return p


def settle(ms=500):
    time.sleep(ms / 1000)
    p.wait("window.plane.ready()", 60)


def shot(n):
    if SH:
        time.sleep(0.5)
        p.shot(os.path.join(SH, n + ".png"))


def js(c):
    return p.js("return " + c)


def seen(sel):
    """se ve de verdad y nada lo tapa"""
    return p.js(f"""const e = document.querySelector({json.dumps(sel)}); if (!e) return false; const b = e.getBoundingClientRect(); if (b.width < 1 || b.height < 1) return false;
        const x = b.left + b.width / 2, y = b.top + b.height / 2, t = document.elementFromPoint(x, y); return !!t && (e === t || e.contains(t));""")


def click(sel):
    """clic de ratón de verdad en el centro de lo que se ve"""
    r = p.rect(sel)
    if not chk(r and r[2] > 0 and seen(sel), f"no se puede pulsar {sel}"):
        return
    p.mouse("mouseMoved", r[0], r[1])
    p.mouse("mousePressed", r[0], r[1], "left", 1, 1)
    p.mouse("mouseReleased", r[0], r[1], "left", 0, 1)
    settle(350)


def clean(where):
    chk(not p.errors, f"{where}: errores en consola {p.errors[:3]}")
    chk(not p.failed, f"{where}: peticiones fallidas {p.failed[:3]}")
    p.errors.clear()
    p.failed.clear()


def pick(kind):
    """primera vez: avión, tamaño y cómo se hace"""
    chk(p.wait("document.querySelector('#gal[open], .gal[open]')", 60), "la primera visita no abre la galería")
    settle()
    shot(f"{kind}_1_galeria")
    click(".gal .gfoot .big")
    chk(p.wait("document.querySelector('#s-start').open", 60), "tras elegir avión no pregunta el tamaño")
    settle()
    shot(f"{kind}_2_tamano")
    click("#s-start [data-z]:last-of-type")
    span = js("window.plane.design().wing.span")
    chk(span > 1000, f"«Grande» no agranda el avión ({span})")
    click(f'#s-start [data-m="{kind}"]')
    chk(not js("document.querySelector('dialog[open]')"), "queda una ventana abierta")
    chk(js("window.plane.method()") == kind, "no queda la forma de hacerlo elegida")
    chk(js("window.plane.simple.state().stage") == 2, "no pasa a «Hacerlo»")
    settle(900)
    shot(f"{kind}_3_listo")


def t_enlaces():
    r = subprocess.run(["node", "--no-warnings", os.path.join(HERE, "share_check.mjs")], capture_output=True, text=True)
    chk(r.returncode == 0, r.stdout[-900:] + r.stderr[-600:])
    print("  ", r.stdout.strip().splitlines()[-1] if r.stdout.strip() else "")


def t_impresora():
    page()
    pick("print3d")
    chk(js("window.plane.simple.state().stage") == 2, "«Siguiente» no lleva a «Hacerlo»")
    if js("window.plane.stats().not_fitting") > 0:
        click('#simple [data-s="cut"]')
        settle(900)
    chk(js("window.plane.stats().not_fitting") == 0, "«Partirlas» no deja todo a la medida de la impresora")
    p.js("const e = document.querySelector('#s-bed'); e.value = '180x180x180'; e.dispatchEvent(new Event('change', { bubbles: true }))")
    settle()
    chk(js("window.plane.design().print.bed.join()") == "180,180,180", "no cambia la impresora")
    settle(900)                                                 # 125 cm en una impresora de 18 cm: el ala es más ancha que la cama y cortar no basta
    chk(js("window.plane.stats().not_fitting") > 0 and seen('#simple [data-s="shrink"]'), "no dice que el avión es grande para la impresora")
    shot("print3d_4b_no_cabe")
    click('#simple [data-s="shrink"]')
    chk(p.wait("window.plane.stats().not_fitting === 0 && !window.plane.simple.state().busy", 90), "«Reducir el avión» no lo arregla")
    chk(js("window.plane.design().wing.span") >= 700, "lo encoge demasiado")
    click('#simple [data-s="mat"][data-v="pla"]')
    chk(js("window.plane.design().print.material") == "pla", "no cambia el plástico")
    chk(seen('#simple [data-s="zip"]'), "no se ve «Descargar piezas»")
    shot("print3d_4_hacerlo")
    click('#simple [data-s="stage"][data-v="3"]')
    settle(900)
    chk("Lista de compra" in js("document.querySelector('#simple').textContent"), "falta la lista de compra")
    shot("print3d_5_armarlo")
    click('#simple .s-foot .primary')
    chk(js("window.plane.explode()"), "«Ver despiece» no separa el avión")
    clean("impresora")


def t_foamboard():
    page(1366, 768)
    pick("foamboard")
    click('#simple [data-s="how"][data-v="pdf"]')               # el número de planchas es el de las plantillas
    chk(p.wait("window.plane.simple.state().sheets > 0", 60), "no cuenta las planchas")
    shot("foamboard_4_hacerlo")
    click('#simple [data-s="sheets"]')
    settle(800)
    shot("foamboard_4b_planchas")
    click('#simple [data-s="how"][data-v="trace"]')
    click('#simple [data-s="trace"]')
    chk(p.wait("window.plane.trace.state().total > 0 && !window.plane.trace.state().loading", 90), "no abre «Trazar en la plancha»")
    settle(800)
    chk(js("document.body.classList.contains('trace-on')"), "«Trazar» no ocupa la pantalla")
    shot("foamboard_4c_trazar")
    p.js("window.plane.trace.close(); return 1")
    settle()
    chk(seen("#simple .s-foot .primary"), "al salir de «Trazar» no vuelve el panel")
    click('#simple .s-tabs [data-v="3"]')
    shot("foamboard_5_armarlo")
    click('#simple [data-s="fold"]')
    chk(p.wait("window.plane.fold.state().open && !window.plane.fold.state().loading", 90), "no abre «Armar por partes»")
    settle(1200)
    shot("foamboard_6_por_partes")
    p.js("window.plane.fold.close(); return 1")
    settle()
    chk(seen("#simple .s-foot .primary"), "al salir de «Armar» no vuelve el panel")
    clean("foamboard")


def t_interruptor():
    page()
    pick("print3d")
    d = "JSON.stringify((({ name, ...r }) => r)(window.plane.design()))"
    a = js(d)
    click('#ui-sw [data-ui="full"]')
    chk(seen("#steps button") and not seen("#simple"), "«Avanzado» no enseña los pasos de siempre")
    chk(seen('#ui-sw [data-ui="simple"]'), "en «Avanzado» no se ve el interruptor")
    chk(js(d) == a, "cambiar de modo cambia el avión")
    shot("todas")
    p.js("window.plane.set('wing.dihedral', 5); return 1")
    settle()
    b = js(d)
    click('#ui-sw [data-ui="simple"]')
    chk(seen("#simple .s-foot .primary") and not seen("#steps button"), "no vuelve al panel Simple")
    chk(js(d) == b and js("window.plane.design().wing.dihedral") == 5, "volver a Simple pierde lo cambiado")
    click('#simple [data-s="stage"][data-v="1"]')
    chk(js("document.querySelectorAll('#simple .ptile').length") == 8, "no están las ocho partes en el paso 1")
    click('#simple .ptile[data-part="fuselage"]')
    chk(p.wait("document.querySelector('#partes[open]') && !window.plane.parts.busy()", 60) and seen('#partes [data-val="twin_boom"]'), "«Cuerpo» no abre las tarjetas con la doble viga")
    shot("partes")
    click('#simple .ptile[data-part="fuselage"]')
    chk(not js("document.querySelector('#partes[open]')"), "otro toque en «Cuerpo» no cierra las tarjetas")
    click('#ui-sw [data-ui="full"]')
    time.sleep(0.8)
    p.goto(URL)
    settle()
    chk(not js("document.documentElement.classList.contains('simple')"), "no recuerda «Avanzado»")
    chk(js("window.plane.design().wing.dihedral") == 5, "al recargar no está el avión")
    clean("interruptor")


def t_compartir():
    page()
    pick("print3d")
    p.js("window.plane.set('wing.dihedral', 6); window.__copied = ''; navigator.clipboard.writeText = async (t) => { window.__copied = t; }; return 1")
    settle()
    click("#b-share")
    p.wait("!!document.querySelector('#h-compartir[open]')", 20)
    click("#h-compartir [data-k=cp]")
    chk(p.wait("window.__copied", 30), "«Compartir» no copia nada")
    u = js("window.__copied")
    chk("#p=1." in u and len(u) < 4000, f"enlace raro: {u[:80]}")
    want = js("JSON.stringify((({ build, ...r }) => r)(window.plane.design())) + window.plane.method()")
    # otra persona, que ya tenía su avión (de foamboard: el del enlace sale como lo hizo quien lo manda)
    page()
    pick("foamboard")
    p.js("window.plane.set('wing.dihedral', 1); return 1")
    time.sleep(1)
    mine = js("JSON.stringify(window.plane.design())")
    p.goto("about:blank") if False else None
    p.ws.call("Page.navigate", url=u)
    time.sleep(0.5)
    p.js("location.reload(); return 1") if js("location.hash") else None
    chk(p.wait("window.plane && window.plane.simple && window.plane.design().wing.dihedral === 6", 60), "el enlace no abre el avión")
    settle()
    same = "JSON.stringify((({ build, ...r }) => r)(window.plane.design())) + window.plane.method()"
    chk(js(same) == want, "el avión del enlace no es idéntico")
    chk(not js("location.hash"), "la dirección no se limpia")
    chk(seen('#simple [data-s="mine"]'), "no avisa de que es un avión compartido")
    shot("compartido")
    click('#simple [data-s="mine"]')
    chk(js("JSON.stringify(window.plane.design())") == mine, "«Volver al mío» no devuelve el tuyo")
    p.js(f"location.hash = {json.dumps(u.split('#', 1)[1])}; return 1")
    chk(p.wait("window.plane.design().wing.dihedral === 6", 30), "pegar el enlace con la página abierta no hace nada")
    settle()
    click('#simple [data-s="keep"]')
    chk(js("Object.keys(JSON.parse(localStorage.getItem('mech3d.plane.saved') || '{}')).length") == 1, "«Quedarme con este» no guarda el tuyo")
    clean("compartir")
    # alguien que entra por primera vez con el enlace: nada de galería
    page(url=u)
    chk(js("window.plane.design().wing.dihedral") == 6 and not js("document.querySelector('dialog[open]')"), "la primera visita con enlace no va directa al avión")
    shot("compartido_nuevo")
    clean("compartir, visitante nuevo")


def t_ajeno():
    """enlaces hechos a mala idea o rotos: ni código, ni página muerta, y tu avión sigue"""
    page()
    pick("print3d")
    time.sleep(0.8)
    mine = js("JSON.stringify(window.plane.design())")
    mk = """const enc = (o) => '#p=0.' + btoa(unescape(encodeURIComponent(typeof o === 'string' ? o : JSON.stringify(o)))).replace(/\\+/g, '-').replace(/\\//g, '_').replace(/=+$/, ''); window.__pwn = 0;
        const X = '"><img src=x onerror="window.__pwn=1"><svg onload=window.__pwn=1>', d = window.plane.design();"""
    for n, h in {"cortado": "'#p=1.abcdef'", "no es un avión": "enc({ a: 1 })", "infinito": "enc('{\"wing\":{\"span\":1e999}}')"}.items():
        p.js(mk + f" location.hash = {h}; return 1")
        chk(p.wait("document.querySelector('#toasts .err')", 40), f"{n}: no avisa")
        p.js("document.querySelectorAll('#toasts .toast').forEach((e) => e.remove()); return 1")
        settle()
        chk(js("JSON.stringify(window.plane.design())") == mine, f"{n}: se pierde tu avión")
    for n, h in {"código en los textos": "enc({ ...d, name: X, wing: { ...d.wing, airfoil: X, tip_airfoil: X, tip: { shape: X }, shape: X }, assist: { ...d.assist, type: X }, paint: { scheme: X, colors: [X, X, X] }, tail: { type: X }, engines: { layout: X }, gear: { kind: X } })",
                 "medidas absurdas": "enc({ ...d, wing: { ...d.wing, span: 99999, root_chord: 0, structure: { mode: 'ribs', rib_spacing: 0.0001 }, spars: 'z' }, cuts: { wing: Array(199).fill(1) } })",
                 "todo cambiado": "enc({ wing: { span: 'a' }, htail: 5, fuselage: [], print: null, engines: 7, wing2: [], struts: 'x', gear: 3, tail: 9, paint: 4, foam: 2, assist: 1 })"}.items():
        p.js(mk + f" location.hash = {h}; return 1")
        time.sleep(1.5)
        chk(p.wait("window.plane.ready()", 60), f"{n}: la página no responde")
        for s in (2, 3, 1):
            p.js(f"window.plane.simple.stage({s}); return 1")
            settle(300)
        p.js("window.plane.simple.ui('full'); return 1")
        for s in range(6):
            p.js(f"window.plane.step({s}); return 1", raise_=False)
            time.sleep(0.15)
        p.js("window.plane.simple.ui('simple'); return 1")
        chk(not js("window.__pwn"), f"{n}: se ejecutó código del enlace")
        exc = [e for e in p.errors if e.startswith("EXC")]
        chk(not exc, f"{n}: {exc[:2]}")
        p.errors.clear()
        p.js("window.plane.simple.act('mine'); return 1", raise_=False)
        settle(700)
        chk(js("JSON.stringify(window.plane.design())") == mine, f"{n}: no se puede volver al tuyo")
    p.failed.clear()
    # un avión que dejó la página muerta: al recargar vuelve el tuyo
    p.js("localStorage.setItem('mech3d.plane.before_link', localStorage.getItem('mech3d.plane.current')); localStorage.setItem('mech3d.plane.current', '{\"wing\":{\"span\":5}}'); localStorage.setItem('mech3d.plane.link_try', '1'); return 1")
    p.goto(URL)
    settle()
    chk(js("window.plane.design().wing.span") == json.loads(mine)["wing"]["span"], "tras un enlace que bloquea la página no vuelve tu avión")


SIZES = [(1920, 1080), (1366, 768), (1280, 720), (1024, 768), (768, 1024), (390, 844), (360, 640)]


def t_pantallas():
    page()
    pick("foamboard")
    p.js("window.plane.simple.act('how', 'pdf'); return 1")
    p.wait("window.plane.simple.state().sheets > 0", 5)
    for w, h in SIZES:
        p.size(w, h, w < 900)
        settle(700)
        for s in (1, 2, 3):
            p.js(f"window.plane.simple.stage({s}); return 1")
            settle(500)
            r = p.js("""const V = [...document.querySelectorAll('#bar button, #simple button, #simple select, #s-view button')].filter((e) => { const b = e.getBoundingClientRect(); return b.width > 0 && b.height > 0 && getComputedStyle(e).visibility !== 'hidden'; });
                const small = V.filter((e) => { if (e.matches('.u-lab')) return false; const b = e.getBoundingClientRect(); return b.height < 34 || b.width < 34; }).map((e) => e.id || e.textContent.trim()), v = document.querySelector('#view').getBoundingClientRect(), out = V.filter((e) => { const b = e.getBoundingClientRect(); return b.right > innerWidth + 1 || b.left < -1; }).map((e) => e.id || e.textContent.trim());
                return { over: document.documentElement.scrollWidth - innerWidth, vw: v.width, vh: v.height, n: V.length, small, out };""")
            t = f"{w}×{h} paso {s}"
            chk(r["over"] <= 0 and not r["out"], f"{t}: se sale de la pantalla {r['over']} {r['out']}")
            chk(r["vw"] >= 300 and r["vh"] >= (190 if s == 1 else 160), f"{t}: el avión se ve en {r['vw']:.0f}×{r['vh']:.0f}")
            if s == 2 and w < 500:
                room = js("document.querySelector('#simple .s-body').clientHeight")
                chk(room >= (300 if h > 700 else 210), f"{t}: quedan {room} px para las opciones")
            chk(not r["small"], f"{t}: botones pequeños {r['small']}")
            chk(seen("#simple .s-foot .primary"), f"{t}: no se ve el botón principal")
            chk((js("!!document.querySelector('.mpanel #ui-sw')") if w <= 820 else seen('#ui-sw [data-ui="full"]')) and seen("#b-share"), f"{t}: no se ve el interruptor o «Compartir»")
            if s == 2 or w < 700:
                shot(f"pantalla_{w}_{s}")
        print(f"   {w}×{h}: {r['n']} controles", flush=True)
    clean("pantallas")


def t_balsa():
    """un visitante con el teléfono: balsa de principio a fin, y cambiar a las otras dos formas y volver sin perder nada"""
    page(390, 844)
    pick("balsa")
    chk(js("window.plane.method()") == "balsa", "no quedó en balsa")
    chk(p.wait("window.plane.balsa.state().ready", 90), "no sale la estructura de madera")
    n, span = js("window.plane.balsa.state().sheets"), js("window.plane.design().wing.span")
    chk(n > 10, f"pocas planchas: {n}")
    settle(400)
    shot("balsa_3_planchas")
    chk("Beta" in js("document.querySelector('#simple').innerText"), "falta el aviso «Beta»")
    chk(seen('#simple [data-s="balzip"]'), "el botón del ZIP no se ve o está tapado")
    chk(js("document.documentElement.scrollWidth <= innerWidth"), "se desborda a lo ancho")
    for other, wait in (("foamboard", "window.plane.simple.state().sheets > 0"), ("print3d", "window.plane.method() === 'print3d'")):
        p.js("window.plane.simple.stage(1)")
        settle()
        p.js(f"document.querySelector('#simple [data-s=\"{other}\"]').scrollIntoView({{ block: 'center' }})")
        click(f'#simple [data-s="{other}"]')
        p.js("window.plane.simple.stage(2)")
        if other == "foamboard":
            p.js("window.plane.simple.act('how', 'pdf')")
        chk(p.wait(wait, 60), f"al cambiar a {other} no sale lo suyo")
        settle()
        chk(js(f"window.plane.method() === '{other}' && !document.querySelector('#simple [data-s=balzip]') && !document.querySelector('#simple [data-balbox]')"), f"en {other} queda algo de balsa")
        shot(f"balsa_a_{other}")
        p.js("window.plane.simple.stage(1)")
        settle()
        p.js("document.querySelector('#simple [data-s=\"balsa\"]').scrollIntoView({ block: 'center' })")
        click('#simple [data-s="balsa"]')
        p.js("window.plane.simple.stage(2)")
        chk(p.wait("window.plane.balsa.state().ready", 90), f"al volver de {other} no sale la madera")
        chk(js("window.plane.balsa.state().sheets") == n and js("window.plane.design().wing.span") == span, f"al volver de {other} es otro avión")
    p.js("window.plane.simple.stage(3)")
    settle(500)
    shot("balsa_4_armar")
    chk(seen('#simple [data-s="balfold"]'), "el botón de armar no se ve")
    click('#simple [data-s="balfold"]')
    chk(p.wait("window.plane.fold.state().open && !window.plane.fold.state().loading", 60), "no abre el armado")
    p.js("window.plane.fold.close()")
    settle()
    clean("balsa")


def link(h, wait=True):
    """llegar desde otra página con #…, como desde el inicio (una carga nueva, no un cambio de #)"""
    p.ws.call("Page.navigate", url="about:blank")
    time.sleep(0.3)
    p.ws.call("Page.navigate", url=URL + h)
    time.sleep(0.6)
    if wait:
        chk(p.wait("window.plane && window.plane.simple && document.documentElement.classList.contains('s-ready')", 90), f"{h}: la página no carga")
        settle(900)


NOW = "(() => { const d = window.plane.design(), s = window.plane.simple.state(); return [(d.assist || {}).type, d.wing.span, window.plane.method(), s.stage, !!document.querySelector('dialog[open]'), location.hash]; })()"
SAVED = "Object.fromEntries(Object.entries(JSON.parse(localStorage.getItem('mech3d.plane.saved') || '{}')).map(([k, x]) => [k, [x.design.wing.span, x.stage]]))"


def t_inicio():
    """los enlaces de la página de inicio: #new, #open, #open=…; nunca se pierde un avión"""
    page(390, 844, url=URL + "#new=biplane&span=800&make=foamboard")
    chk(js(NOW) == ["biplane", 800, "foamboard", 2, False, ""], f"#new no entra al paso 2 con lo elegido: {js(NOW)}")
    chk(js("window.plane.simple.state().how") == "trace" and seen('#simple [data-s="trace"]') and js("!!document.querySelector('#simple .s-body [data-s=pdf]')"), "en el teléfono, foamboard no abre con regla y con el PDF debajo")
    shot("inicio_foamboard_tel")
    link("#new=trainer")
    chk(js(NOW) == ["trainer", 1000, "print3d", 2, False, ""], f"#new sin tamaño ni forma: {js(NOW)}")
    chk(list(js(SAVED).values()) == [[800, 2]], f"el avión de antes no queda guardado en su paso: {js(SAVED)}")
    r = p.js("return ['.s-body [data-s=topc]', '.s-foot .primary', '.s-foot [data-s=stage]'].map((q) => { const b = document.querySelector('#simple ' + q).getBoundingClientRect(); return [Math.round(b.width), Math.round(b.height)]; })")
    chk(r[0][0] > 300 and r[0][1] >= 44 and r[1][1] >= 48 and r[2][1] >= 48, f"«Abrir en el computador», «Descargar piezas» o «Armarlo» son pequeños: {r}")
    link("")
    chk(js(NOW)[0] == "trainer" and len(js(SAVED)) == 1, "recargar crea otro avión")
    for h, want in {"#new=nada&span=900": ["trainer", 1000, "print3d"], "#new=trainer&span=99999&make=oro": ["trainer", None, "print3d"], "#new=triplane&span=-5&make=balsa": ["triplane", 850, "balsa"], "#new=__proto__": ["triplane", 850, "balsa"]}.items():
        link(h)
        n = js(NOW)
        chk(n[0] == want[0] and (n[1] == want[1] if want[1] else 500 < n[1] < 3000) and n[2] == want[2] and n[3] == 2 and not n[4], f"{h}: {n}")
    n0 = len(js(SAVED))
    link("#new=trainer&make=balsa")
    chk(js(NOW)[2] == "balsa" and js(NOW)[3] == 2, f"balsa: {js(NOW)}")
    chk(len(js(SAVED)) == n0, f"el biplano estaba ya igual o no se guardó una sola vez: {js(SAVED)}") if n0 > 3 else None
    name = js("Object.entries(JSON.parse(localStorage.getItem('mech3d.plane.saved'))).find(([k, x]) => x.design.wing.span === 800)[0]")
    from urllib.parse import quote
    link("#open=" + quote(name))
    chk(js(NOW)[:4] == ["biplane", 800, "foamboard", 2], f"#open=<nombre>: {js(NOW)}")
    p.js("window.plane.simple.stage(3)")
    link("#open")
    chk(js(NOW)[:4] == ["biplane", 800, "foamboard", 3], f"#open no sigue donde estaba: {js(NOW)}")
    n1 = len(js(SAVED))
    link("#open=no%20existe%20%E0%A4%A")
    chk(js(NOW)[:2] == ["biplane", 800] and js("document.querySelectorAll('#toasts .toast').length") > 0, "un avión que ya no está no se explica")
    link("#new=triplane")
    chk(len(js(SAVED)) == n1 and js(SAVED)[name] == [800, 3], f"el que ya estaba guardado se duplica o no apunta su paso: {js(SAVED)}")
    # el navegador no deja guardar: no se cambia de avión y se dice
    p.js("window.plane.set('wing.span', 777); return 1")
    settle(700)
    p.js("const S = Storage.prototype.setItem; Storage.prototype.setItem = function (k, v) { if (k === 'mech3d.plane.saved') throw new Error('lleno'); return S.call(this, k, v); }; location.hash = '#new=trainer'; return 1")
    settle(900)
    chk(js(NOW)[:2] == ["triplane", 777] and js("document.querySelectorAll('#toasts .err').length") == 1, f"sin sitio se pierde el avión: {js(NOW)}")
    clean("inicio")
    # Avanzado: directo a su pantalla de descargar
    page(1366, 768, url=URL + "?ui=full#new=biplane&make=print3d")
    chk(js("window.plane.stepId()") == "print" and not js("document.documentElement.classList.contains('simple')") and not js("!!document.querySelector('dialog[open]')"), "en Avanzado, #new no abre el paso de imprimir")
    clean("inicio, Avanzado")
    # las sugerencias, desde el inicio
    page(1366, 768, url=URL + "#feedback")
    chk(p.wait("document.querySelector('#cm[open] textarea')", 10) and not js("!!document.querySelector('.gal[open]')"), "#feedback no abre la ventana, o sale la galería encima") if js("!!window.M3D_COMMUNITY") else None


def t_atras():
    """«atrás» desde el taller y desde la Comunidad vuelve al inicio; cerrar la Comunidad deja en el taller"""
    root = URL.rsplit("/", 1)[0]
    if not js_public():
        print("   (sólo en la versión pública)")
        return
    page(390, 844, url=URL + "#new=biplane")
    for go in ("back", "tab"):
        p.ws.call("Page.navigate", url=root + "/")
        p.wait("/^\\/(es)?$/.test(location.pathname) && document.readyState === 'complete'", 30)
        p.js("location.href = '/community'; return 1")
        chk(p.wait("document.querySelector('#sh-page') && !document.querySelector('#sh-page').hidden", 60), "/community no abre la Comunidad")
        time.sleep(0.6)
        if go == "back":
            p.js("document.querySelector('#sh-tabs [data-tab=mine]').click(); return 1")
            chk(p.wait("(history.state || {}).sh === 'mine'", 10), "«Mis aviones» no se abre")      # (con el PC cargado tarda; «atrás» antes de que se abra no es lo que se prueba)
            time.sleep(0.4)
            p.js("history.back(); return 1")
            chk(p.wait("/^\\/(es)?$/.test(location.pathname)", 10), "«atrás» desde la Comunidad no vuelve al inicio")
        else:
            click("#sh-tabs [data-tab=taller]")
            p.wait("document.querySelector('#sh-page').hidden", 8)
            time.sleep(0.8)
            chk(js("location.pathname === '/workshop' && document.querySelector('#sh-page').hidden") and js(NOW)[0] == "biplane", "cerrar la Comunidad no deja en el taller con tu avión")
            p.js("history.back(); return 1")
            chk(p.wait("/^\\/(es)?$/.test(location.pathname)", 10), "«atrás» desde el taller no vuelve al inicio")
    # con el menú ☰, sin perder un cambio recién hecho
    link("#open")
    p.js("window.plane.set('wing.span', 930); return 1")
    click("#bar .mbtn")
    shot("menu_tel")
    click("#bar .m-home")
    chk(p.wait("/^\\/(es)?$/.test(location.pathname)", 15), "el menú no lleva al inicio")
    chk(js("JSON.parse(localStorage.getItem('mech3d.plane.current')).wing.span") == 930, "salir al inicio pierde el último cambio")


def js_public():
    global p
    p = p or Page(URL, 390, 844, mobile=True, lang="es", ui=None)
    return js("!!window.M3D_SHARED || !!(document.querySelector('meta[name=mech3d-version]'))")


def t_bajar():
    """después de descargar, un estado que no se va; y si falla, se dice sin tecnicismos y se puede repetir"""
    page(390, 844, url=URL + "#new=biplane&make=print3d")
    chk(not js("!!document.querySelector('#simple .s-don, #cm-wait')") and not seen("#cm-don"), "se pide donar en el paso 2")
    p.js("window.__f = window.fetch; window.fetch = (u, o) => (/\\/export/.test(String(u)) ? Promise.reject(new TypeError('Failed to fetch')) : window.__f(u, o)); return 1")
    click('#simple [data-s="zip"]')
    chk(p.wait("document.querySelector('.s-fail')", 30), "un fallo al descargar no se dice en el panel")
    chk(js("document.querySelector('.s-fail').innerText").startswith("No terminó la descarga.") and not js("document.querySelectorAll('#toasts .err').length"), "sale el mensaje técnico")
    shot("bajar_fallo")
    p.js("window.fetch = window.__f; return 1")
    click(".s-fail button")
    if p.wait("document.querySelector('#eng-ask,.s-got')", 60) and js("!!document.querySelector('#eng-ask')"):       # (sin aviones preparados, MECH3D_READY=0, pregunta dónde calcular)
        click("#eng-ask [data-a=server]")
    chk(p.wait("document.querySelector('.s-got')", 180), "tras descargar no queda «Piezas descargadas»")
    chk(not js("!!document.querySelector('.s-fail')"), "el fallo se queda")
    time.sleep(3)
    chk(not js("!!document.querySelector('#cm-ask')"), "sale además la tarjeta de donar")
    shot("bajar_listo")
    chk(js("document.querySelector('#simple .s-foot .primary').dataset.v") == "3", "el botón grande no lleva a armarlo")
    p.js("window.plane.simple.stage(1); window.plane.simple.stage(2); return 1")
    settle()
    chk(js("!!document.querySelector('.s-got')"), "se va solo al cambiar de paso")
    p.js("window.plane.set('wing.dihedral', 7); return 1")
    settle(900)
    chk(not js("!!document.querySelector('.s-got')"), "sigue ahí con otro avión")
    p.errors[:] = [e for e in p.errors if "Failed to fetch" not in e]
    clean("bajar")
    # planos de foamboard, en el computador: el PDF es lo marcado de fábrica
    page(1366, 768, url=URL + "#new=trainer&make=foamboard")
    chk(js("window.plane.simple.state().how") == "pdf", "en el computador no sale marcado el PDF")
    p.wait("window.plane.simple.state().sheets > 0", 60)
    settle()
    click('#simple .s-foot [data-s="pdf"]')
    chk(p.wait("document.querySelector('.s-got')", 120), "tras el PDF no queda «Planos descargados»")
    chk("Planos descargados" in js("document.querySelector('.s-got').innerText"), "no habla de planos")
    shot("bajar_planos_pc")
    clean("bajar planos")


def t_ingles():
    """en inglés, el camino normal sin una palabra en español"""
    for kind in ("print3d", "foamboard", "balsa"):
        page(lang=None)
        chk(js("window.i18n && window.i18n.lang()") == "en", "la página no abre en inglés")
        pick(kind)
        for s in (1, 2, 3):
            p.js(f"window.plane.simple.stage({s}); return 1")
            settle(600)
            if kind == "foamboard" and s == 2:
                p.js("window.plane.simple.act('how', 'pdf'); return 1")
                p.wait("window.plane.simple.state().sheets > 0", 60)
            if kind == "balsa":
                chk(p.wait("window.plane.balsa.state().ready", 90), "balsa: no sale la estructura")
                settle(300)
            shot(f"en_{kind}_{s}")
            txt = p.js("return [...document.querySelectorAll('#simple, #bar, #s-view, #toasts')].filter((e) => e.offsetParent !== null || e.id === 'toasts').map((e) => e.innerText).join('\\n')")
            es = [ln for ln in txt.split("\n") if any(f" {x} " in f" {ln.lower().strip('.,:')} " for x in ("de", "la", "el", "los", "las", "con", "para", "tu", "una", "piezas", "planchas", "avión", "alas", "motor de"))]
            chk(not es, f"{kind} paso {s}: en español {es[:5]}")
        m = js("window.i18n.misses().map((x) => Array.isArray(x) ? x[0] : x).filter((t) => !/^[a-z0-9:_.-]+$/.test(t))")          # (los identificadores de perfil no se traducen)
        chk(not m, f"{kind}: sin traducir {m[:12]}")
        clean(f"inglés {kind}")


T = {k[2:]: v for k, v in list(globals().items()) if k.startswith("t_")}
for name in WHAT or T:
    n0 = bad
    t0 = time.time()
    try:
        T[name]()
    except Exception as e:  # noqa: BLE001
        bad += 1
        print("  ✗", name, "se cortó:", repr(e)[:500])
    print(f"{'BIEN' if bad == n0 else 'MAL '} {name} ({time.time() - t0:.0f} s)", flush=True)
if p:
    p.close()
print(f"{ok} bien, {bad} mal")
sys.exit(1 if bad else 0)
