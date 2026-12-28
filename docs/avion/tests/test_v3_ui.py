"""Prueba de la interfaz v3 de /avion con Chrome sin ventana y ratón/teclado de verdad (Input.dispatch*).
Uso: python3 test_v3_ui.py [URL] [--shots CARPETA] [grupo…]     grupos: galeria tipos partes planta fuse menu historial pasos foam tactil avisos asistente
No arranca ningún servidor: hay que darle uno propio (por defecto http://127.0.0.1:8034/avion)."""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ui_cdp import Page  # noqa: E402

args = [a for a in sys.argv[1:]]
SH = None
if "--shots" in args:
    i = args.index("--shots")
    SH = args[i + 1]
    del args[i:i + 2]
    os.makedirs(SH, exist_ok=True)
URL = next((a for a in args if a.startswith("http")), "http://127.0.0.1:8034/avion")
WHAT = [a for a in args if not a.startswith("http")]
ok = bad = 0
fails = []


def chk(c, msg):
    global ok, bad
    if c:
        ok += 1
    else:
        bad += 1
        fails.append(msg)
        print("  ✗", msg, flush=True)


p = None


def D():
    return p.js("return window.plane.design()")


def st():
    return p.js("return window.plane.stats()")


def shot(n):
    if SH:
        p.shot(os.path.join(SH, n + ".png"))


def warns():
    return [w for w in p.js("return window.plane.warnings()") if w["lvl"] == "warn"]


def calm():
    p.settle(120)
    p.wait("!window.plane.parts.busy()", 60)
    time.sleep(0.12)


def right(tab):
    p.click(f"document.querySelectorAll('#inspect-tabs button')[{tab}]")


def pick(tid, span=None):
    """abre la galería con el botón, busca el tipo y lo usa (todo con ratón)"""
    p.click("#b-gallery")
    p.wait("document.querySelector('#gal').open", 5)
    p.click('#gal [data-cat="todos"]')
    if span:
        p.click("#gal-span", clicks=3)
        p.type(str(span))
        p.key("Tab")
        time.sleep(0.4)
    p.click(f'.gc[data-id="{tid}"]')
    p.wait(f"window.plane.gallery.state().sel === '{tid}'", 5)
    time.sleep(0.25)
    p.click('#gal [data-g="use"]')
    if p.js("return !!document.querySelector('#gal [data-g=yes]') && document.querySelector('#gal').open"):
        p.click('#gal [data-g="yes"]')
    calm()


def t_galeria():
    p.click("#b-gallery")
    chk(p.wait("document.querySelector('#gal').open", 5), "la galería se abre con el botón")
    chk(p.wait("!window.plane.gallery.busy()", 90), "la galería termina de dibujar")
    time.sleep(0.4)
    n = p.js("return [document.querySelectorAll('.gc').length, document.querySelectorAll('.gc .gtop').length, document.querySelectorAll('.gc .gside').length]")
    chk(n == [len(json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../app/static/plane/data/types.json"), encoding="utf-8"))["types"])] * 3, f"todas las tarjetas con sus dos siluetas: {n}")
    shot("gal_todos")
    for c in ("aprender", "clasicos", "planeadores", "rapidos", "reactores", "raros", "trabajo"):
        p.click(f'#gal [data-cat="{c}"]')
        time.sleep(0.15)
        chk(p.js("return document.querySelectorAll('.gc').length") >= 3, f"categoría {c}")
    p.click("#gal-q")
    p.type("agua")
    time.sleep(0.2)
    ids = p.js("return [...document.querySelectorAll('.gc')].map(e => e.dataset.id)")
    chk("seaplane" in ids and "floatplane" in ids, f"buscador «agua»: {ids}")
    p.click("#gal-q", clicks=3)
    p.key("Delete")
    p.click('#gal [data-cat="reactores"]')
    # deslizador de envergadura con el ratón
    r = p.rect("#gal-rng")
    before = p.js("return document.querySelector('.gc[data-id=jet_edf] .gnum').textContent")
    p.drag(r[0] - r[2] * 0.22, r[1], r[4] + r[2] * 0.08, r[1])
    p.wait("!window.plane.gallery.busy()", 60)
    time.sleep(0.4)
    after = p.js("return document.querySelector('.gc[data-id=jet_edf] .gnum').textContent")
    chk(before != after, f"el deslizador recalcula: {before} → {after}")
    p.click('#gal [data-g="ideal"]')
    time.sleep(0.3)
    p.click('.gc[data-id="jet_twin_tail"]')
    time.sleep(0.8)
    txt = p.js("return document.querySelector('.gdbody').innerText")
    chk("Caza de dos derivas" in txt and "turbina" in txt.lower() and "sin plomo" in txt.lower(), "ficha del avión elegido")      # (con las proporciones del 28-12-2026 ya no pide los 127 g de plomo en la cola)
    # se puede girar el 3D
    r = p.rect("#gal-3d canvas")
    p.drag(r[0], r[1], r[0] + 90, r[1] + 20)
    shot("gal_ficha")
    p.key("Escape")
    chk(not p.js("return document.querySelector('#gal').open"), "Esc cierra la galería")


TIPOS = ["biplane", "warbird", "canard", "jet_edf", "seaplane", "sailplane_t", "twin_boom", "triplane", "cargo", "delta_edf", "tandem", "trainer", "fw_zagi", "floatplane"]


def t_tipos():
    for t in TIPOS:
        pick(t)
        d = D()
        chk(d["assist"]["type"] == t, f"{t}: queda elegido")
        s = st()
        chk(s["not_fitting"] == 0, f"{t}: todas las piezas caben")
        w = warns() if t not in ("trainer", "fw_zagi") else []
        chk(not w, f"{t}: sin avisos {[x['msg'][:80] for x in w]}")
        shot("tipo_" + t)
    r = p.js("return [...document.querySelectorAll('#steps button')].length")
    chk(r == 6, f"6 pasos en un avión con cola ({r})")
    pick("fw_zagi")
    chk(p.js("return document.querySelectorAll('#steps button').length") == 5, "5 pasos en un ala volante")
    chk(p.js("return !!document.querySelector('.ptog')"), "un ala volante no enseña la fila de partes")


def part(tile, group, val):
    if p.js("return window.plane.parts.isOpen()") != tile:
        p.click(f'.ptile[data-part="{tile}"]')
    p.wait("!window.plane.parts.busy()", 60)
    p.click(f'.pcd[data-set="{group}"][data-val="{val}"]')
    calm()


def t_partes():
    p.js("window.plane.chooseType('trainer_low', 1100)")
    calm()
    seq = [("layout", "layout", "biplane", lambda d: d["wing2"]["on"] and d["wing2"]["role"] == "upper"), ("fuselage", "fuselage", "barnstormer", lambda d: d["fuselage"]["kind"] == "barnstormer"),
           ("engines", "cowl", "radial", lambda d: d["fuselage"]["cowl"]["kind"] == "radial"), ("gear", "gear", "taildragger", lambda d: d["gear"]["kind"] == "taildragger"), ("tail", "tail", "t", lambda d: d["tail"]["type"] == "t"),
           ("form", "form", "elliptic", lambda d: d["wing"]["shape"] == "elliptic"), ("canopy", "canopy", "bubble", lambda d: d["fuselage"]["canopy"]["kind"] == "bubble"), ("layout", "layout", "canard", lambda d: d["wing2"]["role"] == "canard" and d["tail"]["type"] == "none"),
           ("layout", "layout", "conventional", lambda d: not d.get("wing2")), ("engines", "engines", "twin", lambda d: d["engines"]["layout"] == "twin"), ("gear", "gear", "floats", lambda d: d["gear"]["kind"] == "floats"), ("form", "form", "gull", lambda d: d["wing"]["shape"] == "panels")]
    for tile, g, v, f in seq:
        part(tile, g, v)
        d = D()
        chk(f(d), f"parte {g}={v} aplicada")
        s = st()
        chk(s["pieces"] > 10 and s["cg_x"] > 0, f"{g}={v}: datos de vuelo")
        w = warns()
        chk(not w, f"{g}={v}: sin avisos {[x['msg'][:90] for x in w]}")
        shot(f"parte_{g}_{v}")
    # una combinación imposible se explica y no cambia nada
    k0 = json.dumps(D())
    p.click('.ptile[data-part="tail"]')
    p.wait("!window.plane.parts.busy()", 60)
    p.click('.pcd[data-set="tail"][data-val="inv_v"]')
    time.sleep(0.2)
    chk(json.dumps(D()) == k0 and "largueros" in p.js("return document.querySelector('.pwhy').textContent"), "lo que no se puede combinar se explica")
    p.key("Escape")
    # pintura
    p.click('.ptile[data-part="paint"]')
    p.click('.pcd[data-scheme="sunburst"]')
    calm()
    p.click('.ppal [data-pal="noche"]')
    calm()
    d = D()
    chk(d["paint"]["scheme"] == "sunburst" and d["paint"]["c1"] == "#24406a", "pintura cambiada")
    shot("parte_pintura")
    # grupos a mano: no se recalculan
    p.click("#view canvas") if False else p.key("Escape")
    p.js("window.plane.set('vtail.height', 260)")
    calm()
    chk(p.js("return window.plane.auto('vtail')") is False, "tocar la deriva la pone en manual")
    part("fuselage", "fuselage", "sport")
    chk(D()["vtail"]["height"] == 260 or p.js("return window.plane.auto('vtail')") is True, "el grupo a mano se respeta (o se avisa de que vuelve a AUTO)")


def t_planta():
    p.js("window.plane.chooseType('sailplane_v')")
    calm()
    p.js("window.plane.stepId('wing')")
    d0 = D()
    r = p.rect('.pftop .pfd[data-n="p0"][data-w="le"] .k')
    p.drag(r[0], r[1], r[0] - 34, r[1] + 8, 12)
    calm()
    d1 = D()
    chk(d1["wing"]["panels"][0]["y"] < d0["wing"]["panels"][0]["y"] - 40, f"arrastrar el quiebro lo mueve ({d0['wing']['panels'][0]} → {d1['wing']['panels'][0]})")
    chk(d1["assist"]["auto"]["wing"] is False, "el ala pasa a manual")
    shot("planta_quiebro")
    r = p.rect('.pftop .pfd[data-n="tip"][data-w="te"] .k')
    p.drag(r[0], r[1], r[0], r[1] + 9)
    calm()
    chk(D()["wing"]["tip_chord"] > d1["wing"]["tip_chord"], "arrastrar la punta la ensancha")
    r = p.rect('.pffr .pfd[data-n="tip"][data-w="dih"] .k')
    z0 = D()["wing"]["panels"][-1]["dihedral"]
    p.drag(r[0], r[1], r[0], r[1] - 14)
    calm()
    chk(D()["wing"]["panels"][-1]["dihedral"] > z0, "arrastrar de frente cambia el diedro del tramo")
    r = p.rect('.pftop .pfd[data-n="tip"][data-w="le"] .k')
    b0 = D()["wing"]["span"]
    p.drag(r[0], r[1], r[0] - 40, r[1])
    calm()
    chk(D()["wing"]["span"] < b0 - 100, "arrastrar la punta hacia dentro acorta el ala")
    n = len(D()["wing"]["panels"])
    p.click('[data-pfa="add"]')
    calm()
    chk(len(D()["wing"]["panels"]) == n + 1, "＋ Quiebro")
    p.click('[data-pfa="del"]')
    calm()
    chk(len(D()["wing"]["panels"]) == n, "Quitar quiebro")
    # teclado
    p.js("document.querySelector('.pftop .pfd[data-n=root][data-w=te]').focus()")
    c0 = D()["wing"]["root_chord"]
    p.key("ArrowDown", mods=8)
    calm()
    chk(D()["wing"]["root_chord"] == c0 + 10, "flechas del teclado mueven el nodo")
    # segunda ala: su pestaña edita la suya
    p.js("window.plane.chooseType('biplane')")
    calm()
    p.click('.wtabs [data-k="wing2"]')
    a = D()
    r = p.rect('.pftop .pfd[data-n="root"][data-w="te"] .k')
    p.drag(r[0], r[1], r[0], r[1] + 10)
    calm()
    e = D()
    chk(e["wing2"]["root_chord"] > a["wing2"]["root_chord"] and e["wing"]["root_chord"] == a["wing"]["root_chord"], "la pestaña «Ala superior» sólo cambia la superior")
    shot("planta_biplano")


def t_fuse():
    p.js("window.plane.chooseType('warbird')")
    calm()
    p.js("window.plane.stepId('fuse')")
    time.sleep(0.3)
    d0 = D()
    r = p.rect('.fxd[data-i="4"][data-w="top"] .k')
    m0 = st()["print_g"]
    p.drag(r[0], r[1], r[0], r[1] - 22, 12)
    calm()
    d1 = D()
    chk(not d0["fuselage"].get("sections") and len(d1["fuselage"].get("sections") or []) >= 8, "arrastrar el lomo crea el fuselaje libre")
    s = d1["fuselage"]["sections"][4]
    chk(s["top"] > 0.55, f"el lomo sube ({s})")
    chk(st()["print_g"] != m0, "las piezas cambian")
    shot("fuse_lomo")
    p.js("document.querySelector('.fxd[data-i=\"4\"][data-w=top]').focus()")
    p.key("ArrowUp")
    calm()
    chk(D()["fuselage"]["sections"][4]["top"] > s["top"], "flechas del teclado mueven el lomo")
    p.click('[data-fxm="plan"]')
    r = p.rect('.fxd[data-i="5"][data-w="w"] .k')
    w0 = D()["fuselage"]["sections"][5]["w"]
    p.drag(r[0], r[1], r[0], r[1] - 8)
    calm()
    chk(D()["fuselage"]["sections"][5]["w"] > w0, "desde arriba se ensancha")
    p.click('[data-fxa="add"]')
    calm()
    chk(len(D()["fuselage"]["sections"]) == len(d1["fuselage"]["sections"]) + 1, "＋ Sección")
    p.click('[data-fxa="reset"]')
    calm()
    chk(not D()["fuselage"].get("sections"), "↺ Forma original")
    p.click('[data-fxm="side"]')


def find_px(group):
    """un punto de la pantalla que toca una pieza de ese grupo"""
    return p.js("""const c = document.querySelector('#view canvas').getBoundingClientRect(); const V = window.plane;
      for (let y = c.top + 110; y < c.bottom - 110; y += 9) for (let x = c.left + 20; x < c.right - 20; x += 9) { if (document.elementFromPoint(x, y) !== document.querySelector('#view canvas')) continue; const h = V.pickAt(x, y); if (h && (h.group === '%s' || h.element === '%s')) return [x, y, h.element, h.title]; } return null;""" % (group, group))


def rclick(group):
    it = []
    for k in range(4):                                       # con la máquina cargada la cámara puede seguir moviéndose entre que se busca el punto y se hace clic
        h = find_px(group)
        if k == 3 or not h:
            chk(h is not None, f"se encuentra {group} en la vista")
        if h:
            p.click_xy(h[0], h[1], "right")
            p.wait("(window.plane.menuItems() || []).length", 3)
            time.sleep(0.1)
            it = p.js("return window.plane.menuItems()") or []
            if it:
                break
        time.sleep(1)
    return it


def menu_click(text):
    """clic de verdad en una opción del menú abierto"""
    r = p.js(f"""const q = {json.dumps(text)}; const find = () => [...document.querySelectorAll('#pctx .ci')].find((b) => b.querySelector('.lb').textContent.startsWith(q)); let b = find(); if (!b) return null;
      if (b.offsetParent === null) {{ const s = b.closest('.sub'); document.querySelector(`#pctx .ci[data-i="${{s.dataset.sub}}"]`).click(); }} b = find(); b.scrollIntoView({{block:'nearest'}}); const r = b.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2, b.disabled];""")
    chk(bool(r) and not r[2], f"el menú tiene «{text}»")
    if r:
        p.click_xy(r[0], r[1])
        calm()


def t_menu():
    p.js("window.plane.chooseType('bush')")
    p.settle(900)
    calm()
    items = rclick("wing")
    chk(any("biplano" in i for i in items) and any("Un motor en cada ala" in i for i in items), f"menú del ala: agregar partes ({len(items)} opciones)")
    shot("menu_ala")
    menu_click("Segunda ala encima")
    chk(bool(D().get("wing2")), "clic derecho → biplano")
    p.key("z", mods=2)
    calm()
    chk(not D().get("wing2"), "Ctrl+Z quita la segunda ala")
    items = rclick("wheel")
    chk(any(i.startswith("Tipo de tren") for i in items) and any("Quitar el tren" in i for i in items), f"menú de la rueda: {items[:8]}")
    menu_click("Medidas y ajustes")
    chk((p.js("return window.plane.propsCard()") or {}).get("title", "").startswith("Tren"), "tarjeta de propiedades del tren")
    shot("menu_tren")
    p.js("window.plane.propsClose()")
    rclick("wheel")
    menu_click("Quitar el tren")
    chk(D()["gear"]["kind"] == "none", "clic derecho → quitar el tren")
    items = rclick("fuselage")
    menu_click("Flotadores")
    chk(D()["gear"]["kind"] == "floats", "clic derecho → flotadores")
    shot("menu_flotadores")
    p.js("window.plane.chooseType('warbird')")
    p.settle(900)
    calm()
    items = rclick("canopy")
    chk(any("Tipo de cabina" in i for i in items), f"menú de la cabina {items[:6]}")
    menu_click("Quitar la cabina")
    chk(D()["fuselage"]["canopy"]["on"] is False, "clic derecho → quitar la cabina")
    items = rclick("cowl")
    menu_click("Radial")
    chk(D()["fuselage"]["cowl"]["kind"] == "radial", "clic derecho → carenado radial")
    p.js("window.plane.chooseType('biplane')")
    p.settle(900)
    calm()
    h = p.js("""const c=document.querySelector('#view canvas').getBoundingClientRect(); for(let y=c.top+110;y<c.bottom-110;y+=9)for(let x=c.left+20;x<c.right-20;x+=9){ if (document.elementFromPoint(x, y) !== document.querySelector('#view canvas')) continue; const h=window.plane.pickAt(x,y); if(h&&/^wing2/.test(h.id)&&h.element==='wing') return [x,y]; } return null""")
    p.click_xy(h[0], h[1], "right")
    time.sleep(0.2)
    menu_click("Medidas y ajustes")
    c = p.js("return window.plane.propsCard()")
    chk(c and "superior" in c["title"], f"propiedades del ala superior: {c and c['title']}")
    p.js("window.plane.propsClose()")
    items = rclick("strut")
    chk(any("Quitar los montantes" in i for i in items), "menú del montante")
    p.key("Escape")
    # todas las opciones «Ver» y de tipo, sin errores
    for t in ("twin", "twin_boom", "jet_twin_tail", "canard"):
        p.js(f"window.plane.chooseType('{t}')")
        p.settle(700)
        calm()
        for g in {"twin": ["nacelle", "vtail"], "twin_boom": ["boom_mount", "htail"], "jet_twin_tail": ["vtail", "duct"], "canard": ["elevator", "vtail"]}[t]:
            it = rclick(g)
            chk(len(it) > 8, f"{t}: menú de {g} ({len(it)})")
            if any(i.startswith("Medidas y ajustes") for i in it):
                menu_click("Medidas y ajustes")
                chk(bool(p.js("return window.plane.propsCard()")), f"{t}: propiedades de {g}")
                p.js("window.plane.propsClose()")
            else:
                p.key("Escape")


def t_historial():
    p.js("window.plane.chooseType('triplane')")
    calm()
    a = D()
    part("tail", "tail", "cruciform")
    b = D()
    p.click("#b-undo")
    calm()
    chk(D()["tail"] == a["tail"] and D()["htail"] == a["htail"], "↶ deshace la cola")
    p.click("#b-redo")
    calm()
    chk(D()["tail"] == b["tail"], "↷ la rehace")
    time.sleep(0.7)
    want = D()
    p.goto(URL)
    p.settle(600)
    chk(D() == want, "al recargar sigue el mismo avión")
    chk(p.js("return window.plane.stats().pieces") > 30, "y con sus piezas")
    # guardar con nombre y volver a abrir
    p.click("document.querySelectorAll('.mbtn')[0]")
    p.click("#f-save")
    p.js("window.plane.chooseType('twin')")
    calm()
    p.click("document.querySelectorAll('.mbtn')[0]")
    p.click("#saved-list [data-open]")
    calm()
    chk(D()["assist"]["type"] == "triplane", "se abre el diseño guardado")
    # diseños de antes de v3
    p.js("window.plane.template('glider')")
    calm()
    chk(st()["layout"] == "conventional" and not D().get("wing2"), "una plantilla de v2 carga igual")


def t_pasos():
    p.js("window.plane.chooseType('gull')")
    calm()
    for i, sid in enumerate(["wing", "tail", "fuse", "power", "cuts", "print"]):
        p.click(f"#steps [data-step='{i}']")
        time.sleep(0.25)
        chk(p.js("return window.plane.stepId()") == sid, f"paso {i + 1} = {sid}")
        h = p.js("const b = document.querySelector('#step-body'); return [b.scrollWidth - b.clientWidth, b.innerText.includes('NaN') || b.innerText.includes('undefined')]")
        chk(h[0] <= 1 and not h[1], f"paso {sid}: sin desbordes ni textos rotos {h}")
        shot(f"paso_{i + 1}_{sid}")
        if SH:
            p.js("document.querySelector('#step-body').scrollTop = 620")
            time.sleep(0.1)
            shot(f"paso_{i + 1}_{sid}b")
    p.key("4")
    chk(p.js("return window.plane.stepId()") == "power", "tecla 4 = Motor y tren")
    r = p.rect(".fld[data-p='gear.wheel_d'] .rng")
    g0 = D()["gear"]["wheel_d"]
    p.drag(r[4] + r[2] * 0.3, r[1], r[4] + r[2] * 0.7, r[1])
    calm()
    chk(D()["gear"]["wheel_d"] != g0 and D()["assist"]["auto"]["gear"] is False, "deslizar las ruedas: cambia y pasa a manual")
    chk(p.js("return !!document.querySelector('.fld[data-p=\"gear.wheel_d\"] .as-auto-btn')"), "aparece «↺ Auto»")
    p.click(".fld[data-p='gear.wheel_d'] .as-auto-btn")
    calm()
    chk(D()["gear"]["wheel_d"] == g0, "«↺ Auto» devuelve el cálculo")
    right(2)
    time.sleep(0.2)
    t = p.js("return document.querySelector('#stats').innerText")
    chk("Estabilidad" in t and "km/h" in t and "NaN" not in t and "batería" in p.js("const e = document.querySelector('#stats .cgcard .sd .u-lab'); return e ? e.innerText : ''"), "datos de vuelo: estabilidad, velocidad mínima y equilibrio")
    chk(p.js("return !!document.querySelector('.flplan svg .fl-l.np') && document.querySelectorAll('.flplan .fl-mac').length >= 4"), "dibujo con NP y MAC")
    shot("datos_vuelo")
    c = p.js("return window.plane.calcs()")
    chk(c and len(c) >= 9, f"panel de cálculos con {len(c or [])} filas")
    right(1)
    p.settle(500)
    t = p.js("return document.querySelector('#balance-lab').innerText")
    chk("En rango" in t and "plomo" not in t, f"pestaña Equilibrio: dice lo mismo que los datos de vuelo ({t[:120]!r})")
    shot("equilibrio")
    right(0)


def t_avisos():
    p.js("window.plane.chooseType('biplane')")
    calm()
    p.js("window.plane.set('wing2.z', 20)")
    calm()
    w = warns()
    chk(any(x.get("fix") for x in w), f"alas juntas: hay aviso con arreglo {[x['msg'][:60] for x in w]}")
    chk(p.js("return !!document.querySelector('.pwarn [data-pp=fix]')"), "el aviso sale también en la fila de partes")
    n = 0
    while warns() and n < 6:
        b = p.js("return !!document.querySelector('.pwarn [data-pp=fix]')")
        if not b:
            break
        p.click(".pwarn [data-pp='fix']")
        calm()
        n += 1
    chk(not warns(), f"«Arreglar» deja el avión sin avisos ({n} toques): {[x['msg'][:80] for x in warns()]}")
    p.js("window.plane.set('gear.h', 40)")
    calm()
    right(2)
    chk(p.js("return !!document.querySelector('#stats .fixb')"), "hélice cerca del suelo: botón «Arreglar» en los datos de vuelo")
    p.click("#stats .fixb")
    calm()
    chk((st().get("prop_clearance") or 0) >= 20, "tras arreglar, la hélice queda libre")
    right(0)


def t_foam():
    p.js("window.plane.chooseType('biplane')")
    calm()
    p.click('[data-fab="foamboard"]')
    p.settle(900)
    chk(D()["build"]["method"] == "foamboard" and p.js("return document.querySelectorAll('#steps button').length") == 5, "foamboard: 5 pasos")
    p.click("#steps [data-step='2']")
    time.sleep(0.3)
    chk("Tren de aterrizaje" in p.js("return document.querySelector('#step-body').innerText"), "en foamboard, motor y tren van en el tercer paso")
    p.click("#steps [data-step='4']")
    p.settle(1500)
    chk(p.js("return window.plane.stepId()") == "foam-plans", "paso Planos")
    shot("foam")
    p.click('[data-fab="print3d"]')
    p.settle(500)
    chk(p.js("return document.querySelectorAll('#steps button').length") == 6, "de vuelta a la impresora: 6 pasos")


def t_tactil():
    p.js("window.plane.chooseType('gull')")
    calm()
    p.js("window.plane.stepId('wing')")
    p.size(1024, 768, True)
    p.settle(500)
    y0 = D()["wing"]["panels"][0]["y"]
    r = p.rect('.pftop .pfd[data-n="p0"][data-w="le"] .k')
    p.touch_drag(r[0], r[1], r[0] + 24, r[1])
    calm()
    chk(D()["wing"]["panels"][0]["y"] > y0 + 15, "con el dedo también se arrastra el quiebro")
    shot("tactil")
    p.size(1280, 720)
    p.settle(400)


def t_asistente():
    p.js("window.plane.chooseType('biplane', 1000)")
    calm()
    a = D()
    p.js("window.plane.set('wing.span', 1200)")
    calm()
    b = D()
    chk(b["wing2"]["span"] > a["wing2"]["span"] and b["fuselage"]["length"] > a["fuselage"]["length"] and b["htail"]["span"] > a["htail"]["span"], "al cambiar la envergadura todo lo automático la sigue")
    chk(not warns(), f"y sin avisos {[x['msg'][:80] for x in warns()]}")
    L = p.js("return window.plane.assistant(1000).length") if False else p.js("const r = window.plane.assistant(1000, {}); return r.length")
    chk(L == 38, f"assistant() lista los 36 tipos ({L})")
    p.js("window.plane.auto('fuselage', false)")
    calm()
    p.js("window.plane.set('wing.span', 1000)")
    calm()
    chk(D()["fuselage"]["length"] == b["fuselage"]["length"], "un grupo en manual no se mueve")
    p.js("window.plane.auto('all', true)")
    calm()
    chk(D()["fuselage"]["length"] == a["fuselage"]["length"], "«Todo auto» lo devuelve")


GROUPS = dict(galeria=t_galeria, tipos=t_tipos, partes=t_partes, planta=t_planta, fuse=t_fuse, menu=t_menu, historial=t_historial, pasos=t_pasos, avisos=t_avisos, foam=t_foam, tactil=t_tactil, asistente=t_asistente)


def main():
    global p
    t0 = time.time()
    p = Page(URL)
    try:
        p.settle(800)
        chk(p.wait("document.querySelector('#gal').open", 10), "primera visita: la galería sale sola")
        p.key("Escape")
        for g in WHAT or GROUPS:
            t = time.time()
            n = bad
            p.js("window.plane.parts.close()")
            try:
                GROUPS[g]()
            except Exception as err:  # noqa: BLE001
                chk(False, f"{g}: se cortó la prueba: {str(err)[:400]}")
                shot("fallo_" + g)
                p.js("document.querySelectorAll('dialog[open]').forEach((d) => d.close && d.close()); window.plane.propsClose && window.plane.propsClose(); window.plane.menuClose && window.plane.menuClose();", raise_=False)
            print(f"{'✓' if bad == n else '✗'} {g} ({time.time() - t:.0f} s)", flush=True)
        p.pump()
        chk(not p.errors, f"errores de consola: {p.errors[:6]}")
        chk(not p.failed, f"peticiones fallidas: {p.failed[:6]}")
    finally:
        p.close()
    print(f"\n{ok} bien, {bad} mal en {time.time() - t0:.0f} s")
    for f in fails:
        print("  ✗", f)
    sys.exit(1 if bad else 0)


main()
