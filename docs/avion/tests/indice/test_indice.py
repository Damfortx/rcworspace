"""test_indice.py URL [pc|pc-simple|tel|tel-simple|foam|balsa|volante|teclado|movil|ingles|enlace|barra …]: el buscador (indice.js, indice_txt.js).
Cada línea lleva a su pantalla y señala un control que se ve (Simple y Avanzado, computador y teléfono, los tres materiales y un ala volante); los sinónimos, en los dos idiomas, dan algo útil; «/», flechas, Enter, Esc y «atrás»;
/workshop#ir=CLAVE llegando de fuera por primera vez y con el taller abierto; «Ayuda» en la barra y en el menú; la barra, sin nada pisado a ningún ancho. --shots CARPETA guarda capturas."""
import json
import os
import sys
import time

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ui_cdp import Page  # noqa: E402

A = sys.argv[1:]
SH = None
if "--shots" in A:
    k = A.index("--shots")
    SH = A[k + 1]
    del A[k:k + 2]
U = next((a for a in A if a.startswith("http")), "http://127.0.0.1:8190").rstrip("/")
QUE = [a for a in A if not a.startswith("http")] or ["pc", "pc-simple", "tel", "tel-simple", "foam", "balsa", "volante", "teclado", "movil", "ingles", "enlace", "barra"]
ok = mal = 0


def chk(c, t, d=""):
    global ok, mal
    if c:
        ok += 1
    else:
        mal += 1
        print("MAL", t, d if d is not None else "", flush=True)
    return c


def shot(p, n):
    if SH:
        p.shot(f"{SH}/{n}.png")


def abre(w, h, ui, lang="es", at="#new=trainer", ask=False):
    p = Page(U + "/workshop" + at, w, h, mobile=w < 700 or h < 500, ui=ui, lang=lang, ask=ask)
    p.wait("document.documentElement.classList.contains('s-ready')&&window.indice&&window.shared&&window.shop&&window.community&&document.querySelector('#f-model')", 90)
    p.settle(1200)
    return p


# lo que se busca → alguna de estas entradas tiene que salir entre las tres primeras (español e inglés)
SIN = {"dos vigas": "cuerpo tipo:twin_boom", "twin boom": "cuerpo tipo:twin_boom", "doble cola": "cola tipo:jet_twin_tail", "biplano": "alas tipo:biplane", "biplane": "alas tipo:biplane", "dos alas": "alas tipo:biplane", "two wings": "alas tipo:biplane",
       "ala volante": "tipo:fw_zagi volante", "flying wing": "tipo:fw_zagi volante", "sin cola": "cola tipo:fw_zagi", "agua": "tren tipo:amphibian tipo:seaplane tipo:floatplane", "water": "tren tipo:amphibian tipo:seaplane", "turbina": "motor tipo:jet_edf", "jet": "motor tipo:jet_edf",
       "batería": "bateria comprabat", "battery": "bateria comprabat", "pila": "bateria comprabat", "servo": "servos", "mando": "servos probar", "plomo": "plomo", "lead": "plomo", "equilibrio": "cg vuela", "balance": "cg vuela", "CG": "cg", "regla": "regla", "ruler": "regla", "plantilla": "plantillas",
       "template": "plantillas", "láser": "laser", "laser": "laser", "cúter": "cuter", "cutter": "cuter laser", "madera": "balsa", "wood": "balsa", "STL": "bajar modelo", "STEP": "step", "PDF": "plantillas bajar", "imprimir": "imprimir", "print": "imprimir", "modelo": "modelo", "model": "modelo",
       "subir": "modelo publicar", "upload": "modelo", "convertir": "modelo volante", "convert": "modelo volante", "comprar": "comprar", "buy": "comprar", "guardar": "guardar", "save": "guardar", "publicar": "publicar", "publish": "publicar", "donar": "donar", "donate": "donar", "idioma": "idioma", "language": "idioma",
       "bateria q tengo": "tengo bateria", "aleron": "alerones", "bimotor": "tipo:twin motor", "hidroavion": "tipo:amphibian tipo:seaplane cuerpo", "va a volar bien": "vuela", "will it fly": "vuela", "nose heavy": "plomo", "conectar cables": "cables", "wiring": "cables", "perfil": "perfil", "airfoil": "perfil", "tamaño": "tamano",
       "colores": "colores", "deshacer": "deshacer", "undo": "deshacer", "biplnao": "tipo:biplane alas", "ayuda": "ayuda", "help": "ayuda", "how": "ayuda armar", "tutorial": "ayuda", "manual": "ayuda armar", "faq": "ayuda",
       # frases enteras, como se preguntan
       "¿dónde pongo la batería?": "bateria", "where do I put the battery": "bateria", "how do I print it": "imprimir", "como lo imprimo": "imprimir", "cambiar color": "colores", "change color": "colores", "make it bigger": "tamano", "quiero que sea mas grande": "tamano", "cuanto cuesta": "comprar", "what motor do I need": "motor compramotor",
       "que motor compro": "compramotor", "me equivoque": "deshacer", "se cae de cola": "plomo", "how much does it weigh": "peso", "donde estan mis aviones": "mios", "where is my plane": "mios", "avion facil": "tipo:trainer tipo:easy_pusher", "easiest plane": "tipo:trainer", "send to a friend": "compartir", "empezar otra vez": "nuevo", "pegamento": "armar",
       # las palabras de quien diseña aviones
       "ribs": "estructura", "costillas": "estructura", "rib spacing": "estructura", "skin": "estructura", "spar": "largueros", "largueros": "largueros", "wing joiner": "largueros juntas", "servo mount": "soporteservo", "servo mounts": "soporteservo", "soporte de servo": "soporteservo", "hinge": "bisagras", "hinges": "bisagras", "bisagra": "bisagras",
       "hatch": "tapa", "battery hatch": "tapa", "tapa": "tapa", "magnets": "tapa cabina", "imanes": "tapa cabina", "flat floor": "seccion", "floor": "seccion", "piso plano": "seccion", "firewall": "bancada", "cortafuegos": "bancada", "motor mount": "bancada", "former": "balsa foamboard", "cuaderna": "balsa foamboard", "simulator": "simulador", "fly": "simulador", "cowl": "motor bancada"}
# lo que no hay: nada, y «lo más parecido»
NADA = "vase|jarron|wing bolts|lightening holes|winglets|helicopter|retracts|gcode".split("|")
SEEN = "const V = (q) => { const e = document.querySelector(q); return !!e && e.getClientRects().length > 0 && getComputedStyle(e).visibility !== 'hidden'; };"
LIMPIA = """if (document.documentElement.classList.contains('sim-on')) window.simulador.cierra(); for (const d of document.querySelectorAll('dialog[open]')) if (d.id === 'smd') d.dispatchEvent(new Event('cancel', { cancelable: true })); else d.close(); document.querySelector('.menu').classList.remove('open'); if (document.documentElement.classList.contains('sh-on')) await window.shared.close();
  for (const [c,f] of [['radio-on','radio'],['fold-on','fold'],['trace-on','trace']]) if (document.body.classList.contains(c)) window.plane[f].close(); if (window.plane.parts.isOpen()) window.plane.parts.close(); await new Promise((r) => setTimeout(r, 150));"""
SENALA = """const a = document.querySelector('#cm-ask'); if (a) a.remove(); let e = await window.indice.ir(%s); if (!(e instanceof Element)) return null; document.querySelectorAll('#toasts .toast').forEach((t) => t.remove()); let r, x; const m = e.classList.contains('ind-marca'); await new Promise((q) => setTimeout(q, 160));
  for (let k = 0; k < 14; k++) { const b = document.querySelector('#cm-ask'); if (b) b.remove(); if (!e.isConnected) e = document.querySelector('.ind-marca') || e; r = e.getBoundingClientRect(); x = document.elementFromPoint(Math.min(innerWidth-2,Math.max(2,r.left+r.width/2)), Math.min(innerHeight-2,Math.max(2,r.top+Math.min(r.height/2,30)))); if (x && (e.contains(x) || x.contains(e))) break; await new Promise((q) => setTimeout(q, 100)); }
  return { x: x && x.outerHTML.slice(0, 90), q: e.tagName+'#'+e.id+'.'+(e.className.baseVal ?? e.className).slice(0, 60)+' '+e.textContent.trim().slice(0, 40), m, dentro: r.top < innerHeight && r.bottom > 0 && r.left < innerWidth && r.right > 0, ve: !!x && (e.contains(x) || x.contains(e)), simple: document.documentElement.classList.contains('simple') }"""
# las que no llevan a un control: hacen lo suyo (abajo, una a una)
HACEN = {"json", "abrir", "idioma", "inicio", "modo", "ayuda"}
# sólo están en uno de los dos modos: buscarlas en el otro cambia de modo, y lo dice
SOLO_AV = set("datos perfil alerones angulos largueros estructura otraala medcola medcuerpo tapa cortes juntas pesos piezas vistas volante soporteservo bisagras bancada seccion derivas".split())


def sinonimos(p, n):
    for q, L in SIN.items():
        r = [x["id"] for x in p.js(f"return window.indice.busca({q!r})")]
        chk(set(r[:3]) & set(L.split()), f"{n}: «{q}» no da lo que se busca", r[:4])
    for q in ("ribs", "servo mount", "hinge", "firewall", "flat floor", "hatch", "spar"):
        chk([x["id"] for x in p.js(f"return window.indice.busca({q!r})")][:1] == SIN[q].split()[:1], f"{n}: «{q}» no sale primero")
    for q in NADA:
        r = [x["id"] for x in p.js(f"return window.indice.busca({q!r})")]
        chk(not r, f"{n}: «{q}» no existe y sale algo", r[:4])


def una(p, n, i, ui=None):
    if ui:
        p.js(f"if (document.documentElement.classList.contains('simple') !== {'true' if ui == 'simple' else 'false'}) window.plane.simple.ui('{ui}')")
    if i == "deshacer":                                        # (sin nada que deshacer, el botón está apagado: depende de lo que tarden los servos en llegar)
        p.js("const b = document.querySelector('#b-undo'); if (b && b.disabled) { window.plane.set('wing.span', window.plane.design().wing.span + 10); await new Promise((q) => setTimeout(q, 600)); }")
    r = p.js(SENALA % json.dumps(i), raise_=False)
    if chk(isinstance(r, dict) and r.get("m") and r.get("dentro") and r.get("ve"), f"{n}: «{i}» no señala nada que se vea", r) and "-v" in sys.argv:
        print("  ", n, i, "→", r["q"], flush=True)
    if SH:
        shot(p, f"{n}_{i.replace(':', '_')}".replace(" ", "_"))
    p.js(LIMPIA, raise_=False)
    return r if isinstance(r, dict) else {}


def todas(p, n, ui, quita=()):
    L = p.js("return window.indice.todas()")
    for i in L:
        if i in HACEN or i in quita or i.startswith("tipo:") and i not in ("tipo:biplane", "tipo:fw_zagi"):
            continue
        r = una(p, n, i, ui)
        if ui == "simple" and r:
            chk(r["simple"] != (i in SOLO_AV), f"{n}: «{i}» deja en el otro modo", r["simple"])
    return L


def hacen(p, n):
    p.js("await window.indice.ir('copia')"); p.settle(300)
    chk(p.js("return Object.keys(window.plane.simple.savedAll()).length") >= 1, f"{n}: «Guardar una copia» no guarda")
    p.js("window.__c = []; for (const q of ['#f-download', '#f-upload']) document.querySelector(q).addEventListener('click', (e) => { window.__c.push(q); e.stopImmediatePropagation(); }, { capture: true, once: true })")
    p.js("await window.indice.ir('json'); await window.indice.ir('abrir')")
    chk(p.js("return window.__c.join()") == "#f-download,#f-upload", f"{n}: bajar y abrir el diseño", p.js("return window.__c"))
    a = p.js("return document.documentElement.classList.contains('simple')"); p.js("await window.indice.ir('modo')"); p.settle(500)
    chk(p.js("return document.documentElement.classList.contains('simple')") != a, f"{n}: «modo» no cambia"); p.js("await window.indice.ir('modo')"); p.settle(300)
    s = p.js("return window.plane.design().wing.span"); p.js("window.plane.set('wing.span', 1200)"); p.settle(600); p.js("await window.indice.ir('deshacer')"); p.settle(600)
    chk(p.js("return window.plane.design().wing.span") == s, f"{n}: «deshacer»")
    t = p.js("return document.querySelectorAll('.tplbox [data-tpl]').length"); p.js("await window.indice.ir('plantillas5')"); chk(t == 5 and p.js("return document.querySelector('.tplbox').open"), f"{n}: plantillas sencillas", t); p.js(LIMPIA)
    g = p.js("const m = await (window.M3D_I ? M3D_I('./indice_txt.js') : import(performance.getEntriesByType('resource').map((e) => e.name).find((x) => /indice_txt/.test(x)))); const E = new Set([...m.LINEAS, ...m.DETALLES].map((l) => l[0])), G = m.GRUPOS.flatMap((x) => x[1]); return [G.filter((k) => !E.has(k)), G.filter((k, i) => G.indexOf(k) !== i), Object.keys(m.AVANZADO).concat(Object.keys(m.TELEFONO)).filter((k) => !E.has(k)), Object.keys(m.TIPOS).filter((k) => !document || !window.indice.todas().includes('tipo:' + k))]")
    chk(g == [[], [], [], []], f"{n}: claves que no casan en indice_txt.js", g)


if "pc" in QUE:
    p = abre(1366, 768, "full"); todas(p, "pc-av", "full"); hacen(p, "pc-av"); sinonimos(p, "es"); chk(not p.errors, "errores", p.errors[:3]); p.close()
if "pc-simple" in QUE:
    p = abre(1366, 768, "simple"); todas(p, "pc-si", "simple"); chk(not p.errors, "errores", p.errors[:3]); p.close()
if "tel" in QUE:
    p = abre(390, 844, "full"); todas(p, "tel-av", "full"); hacen(p, "tel-av"); chk(not p.errors, "errores", p.errors[:3]); p.close()
if "tel-simple" in QUE:
    p = abre(390, 844, "simple"); todas(p, "tel-si", "simple"); chk(not p.errors, "errores", p.errors[:3]); p.close()
MAT = "tamano dentro separar vuela bateria peso imprimir foamboard balsa cama regla plantillas laser cuter bajar armar antes servos cables probar cortes juntas step largueros piezas soporteservo bisagras bancada seccion tapa estructura"
for m in ("foam", "balsa"):
    if m in QUE:
        for w, h in ((1366, 768), (390, 844)):
            p = abre(w, h, "full"); k = "foamboard" if m == "foam" else "balsa"
            p.js(f"window.plane.method('{k}')" if m == "foam" else "window.plane.balsa.pick()"); p.settle(800); chk(p.js("return window.plane.method()") == k, f"{k}: no cambia")
            p.wait("window.plane.method() !== 'balsa' || window.plane.balsa.state().sheets", 60)
            for ui in ("full", "simple"):
                L = p.js("return window.indice.todas()")
                for i in MAT.split():                      # también las que hoy no salen en la lista: la ayuda las enlaza
                    if i in ("separar",) and i not in L:
                        continue
                    una(p, f"{m} {w} {ui}", i, ui)
            chk(p.js("return window.plane.method()") == k, f"{k}: el buscador cambió el material"); chk(not p.errors, f"{m}: errores", p.errors[:3]); p.close()
if "volante" in QUE:
    for w, h in ((1366, 768), (390, 844)):
        p = abre(w, h, "full", at="#new=fw_zagi")
        for ui in ("full", "simple"):
            L = todas(p, f"ala volante {w} {ui}", ui, {"volante", "deshacer", "comunidad", "publicar", "mios", "tengo", "modelo", "compartir", "donar", "sugerir", "pc"} | ({"motor"} if ui == "simple" else set()))
        chk(not set(L) & {"cola", "cuerpo", "alas", "medcola"}, "ala volante: ofrece partes que no tiene"); una(p, "ala volante", "cola", "full"); una(p, "ala volante", "medcuerpo", "simple"); chk(not p.errors, "errores", p.errors[:3]); p.close()
if "teclado" in QUE:
    p = abre(1366, 768, "full"); p.key("/", text="/"); time.sleep(.4)
    chk(p.js("return document.activeElement.id") == "ind-q" and p.js("return document.activeElement.value") == "", "«/» no lleva al campo"); chk(p.js("return document.querySelectorAll('#ind [data-i]').length") > 40, "sin escribir no sale la lista"); shot(p, "lista_pc")
    r = p.js("const b = document.querySelector('#ind').getBoundingClientRect(), c = document.querySelector('#ind .u-hoja-c'); return [b.left >= 0 && b.right <= innerWidth && b.top >= 0 && b.bottom <= innerHeight, c.scrollWidth - c.clientWidth]"); chk(r == [True, 0], "la ventana se sale", r)
    p.ws.call("Input.insertText", text="bateria"); time.sleep(.4); chk(p.js("return document.querySelectorAll('#ind [data-i]').length") >= 3, "al escribir no hay resultados"); shot(p, "resultados_pc")
    p.key("ArrowDown"); time.sleep(.1); chk(p.js("return document.activeElement.dataset.i") == "bateria", "flecha abajo"); p.key("ArrowUp"); time.sleep(.1); chk(p.js("return document.activeElement.id") == "ind-q", "flecha arriba")
    p.key("ArrowDown"); p.key("Escape"); time.sleep(.2); chk(p.js("return document.activeElement.id") == "ind-q" and p.js("return document.querySelector('#ind-q').value") == "" and p.js("return window.indice.abierto()"), "Esc no borra lo escrito")
    p.key("Escape"); time.sleep(.3); chk(not p.js("return window.indice.abierto()") and p.js("return document.activeElement.id") == "ind-b", "Esc no lo cierra o pierde el foco")
    p.key("/", text="/"); time.sleep(.2); p.ws.call("Input.insertText", text="plomo"); time.sleep(.3); p.key("Enter", text="\r"); time.sleep(1.5); chk(p.js("return !!document.querySelector('#equipo.open') && !window.indice.abierto()"), "Enter no lleva al primero")
    p.key("3"); time.sleep(.3); chk(p.js("return window.plane.stepId()") == "fuse", "las teclas del taller dejan de ir"); p.key("/", text="/"); time.sleep(.3); p.key("1"); time.sleep(.2); chk(p.js("return window.plane.stepId()") == "fuse", "lo que se escribe en el buscador mueve el taller"); p.key("Escape"); p.key("Escape"); time.sleep(.6)
    p.js("document.querySelector('.menu .mbtn').click()"); time.sleep(.2); p.click("#d-name"); p.key("/", text="/"); time.sleep(.2); chk(not p.js("return window.indice.abierto()"), "«/» salta cuando se está escribiendo"); p.key("Escape"); time.sleep(.3)
    # «atrás»: cierra el buscador, y lo que se abrió desde él sigue teniendo su «atrás»
    n0 = p.js("return JSON.stringify(history.state)")
    p.js("window.indice.abre()"); time.sleep(.4); p.js("history.back()"); time.sleep(.6); chk(not p.js("return window.indice.abierto()") and p.js("return location.pathname") == "/workshop", "«atrás» no cierra el buscador")
    p.js("window.indice.abre()"); time.sleep(.3); p.js("await window.indice.ir('servos')"); time.sleep(1); chk(p.js("return document.body.classList.contains('radio-on') && !!(history.state||{}).m3d"), "servos sin su «atrás»"); p.js("history.back()"); time.sleep(.7); chk(not p.js("return document.body.classList.contains('radio-on')") and p.js("return location.pathname") == "/workshop", "«atrás» no cierra los servos")
    p.js("window.indice.abre()"); time.sleep(.3); p.js("await window.indice.ir('comunidad')"); time.sleep(1); p.js("history.back()"); time.sleep(.7); chk(not p.js("return document.documentElement.classList.contains('sh-on')") and p.js("return JSON.stringify(history.state)") == n0 and p.js("return location.pathname") == "/workshop", "«atrás» no sale de Comunidad, o sobra una entrada", p.js("return JSON.stringify(history.state)"))
    p.js("window.plane.radio.open('place')"); time.sleep(.7); p.js("window.indice.abre()"); time.sleep(.3); p.js("history.back()"); time.sleep(.5); chk(p.js("return document.body.classList.contains('radio-on') && !window.indice.abierto()"), "con los servos abiertos, «atrás» cierra los dos"); p.js("history.back()"); time.sleep(.6); chk(not p.js("return document.body.classList.contains('radio-on')") and p.js("return location.pathname") == "/workshop", "y el siguiente «atrás» se sale")
    p.js("window.indice.abre('zzqx')"); time.sleep(.3); chk(p.js("return document.querySelectorAll('#ind [data-i]').length") == 4, "sin resultados: tres parecidos y pedirlo"); shot(p, "nada_pc")
    p.js("window.indice.suma([{ t: 'Prueba rara', s: 'zzqx', h: 'Hacerlo', ir() { window.__x = 1 } }])"); time.sleep(.2); p.js("await window.indice.ir(window.indice.busca('zzqx')[0].id)"); chk(p.js("return window.__x") == 1, "suma()")
    p.js("window.indice.abre('<img src=x onerror=window.__m=1>')"); time.sleep(.4); chk(p.js("return !window.__m && !document.querySelector('#ind img')"), "lo escrito se cuela como página"); p.js("window.indice.cierra()"); time.sleep(.5)
    p.js("window.plane.gallery.open({})"); time.sleep(.6); p.js("document.querySelector('#gal [data-g=close]').focus()"); p.key("/", text="/"); time.sleep(.2); chk(not p.js("return window.indice.abierto()"), "«/» abre el buscador encima de una ventana"); p.js("window.plane.gallery.close()")
    p.click("#ind-b"); time.sleep(.3); chk(p.js("return window.indice.abierto()"), "tocar el campo no lo abre"); p.click("[data-i=perfil]"); time.sleep(.9); chk(p.js("return document.querySelector('[data-sec=w-af]').open && !!document.querySelector('[data-sec=w-af] .ind-marca')"), "tocar una línea no lleva a su sitio"); shot(p, "perfil_pc")
    chk(not p.errors, "errores", p.errors[:3]); p.close()
if "movil" in QUE:
    for w, h, ui in ((390, 844, "full"), (360, 640, "simple"), (844, 390, "full")):
        n = f"teléfono {w} {ui}"; p = abre(w, h, ui); p.js("const a = document.querySelector('#cm-ask'); if (a) a.remove()"); shot(p, f"barra_{w}_{ui}")
        p.click("#ind-b"); time.sleep(.5); chk(p.js("return window.indice.abierto() && document.querySelectorAll('#ind [data-i]').length > 40 && document.activeElement.id !== 'ind-q'"), f"{n}: la lupa no abre la lista, o saca el teclado"); shot(p, f"lista_{w}_{ui}")
        r = p.js("return [...document.querySelectorAll('#ind button,#ind .ind-q')].filter(e=>e.getClientRects().length).map(e=>[e.textContent.slice(0,20),e.getBoundingClientRect().height,e.scrollWidth-e.clientWidth])")
        chk(all(x[1] >= 43.5 for x in r), f"{n}: menos de 44 px", [x for x in r if x[1] < 43.5][:3]); chk(all(x[2] <= 1 for x in r), f"{n}: algo cortado", [x for x in r if x[2] > 1][:3])
        p.js("history.back()"); time.sleep(.6); chk(not p.js("return window.indice.abierto()") and p.js("return location.pathname") == "/workshop", f"{n}: «atrás» no lo cierra")
        p.click(".menu .mbtn"); time.sleep(.5); chk(p.js(SEEN + "return V('#m-ind') && V('#m-ay') && [...document.querySelectorAll('#m-panel .u-mi')].find((e) => e.getClientRects().length).id") == "m-ind", f"{n}: no es lo primero del menú"); chk(p.js("return new URL(document.querySelector('#m-ay').href).pathname") == "/es/ayuda", f"{n}: «Ayuda» no va a /es/ayuda"); shot(p, f"menu_{w}_{ui}")
        p.click("#m-ind"); time.sleep(.6); chk(p.js("return window.indice.abierto() && !document.querySelector('.menu.open')"), f"{n}: desde el menú no se abre")
        p.click("#ind-q"); p.ws.call("Input.insertText", text="laser"); time.sleep(.3); shot(p, f"resultados_{w}_{ui}"); p.click("#ind [data-i=laser]"); time.sleep(1.2); chk(p.js("return !!document.querySelector('.ind-marca') && !window.indice.abierto()"), f"{n}: tocar un resultado no lleva"); shot(p, f"laser_{w}_{ui}")
        chk(not p.errors, f"{n}: errores", p.errors[:3]); p.close()
if "ingles" in QUE:
    p = abre(1366, 768, "full", "en"); sinonimos(p, "en")
    for ui in ("full", "simple"):
        p.js(f"window.plane.simple.ui('{ui}')"); p.js("window.indice.abre()"); p.settle(500); t = p.js("return document.querySelector('#ind').innerText"); shot(p, f"lista_en_{ui}"); chk(not any(x in t for x in ("avión", "Qué ", "Bajar", "Armar", "Dónde", " el ", " la ", " de ")), "inglés: queda español", t[:400]); p.js("window.indice.cierra()"); time.sleep(.5)
    chk(p.js("return document.querySelector('#ind-b').getAttribute('aria-label')") == "Search" and p.js("return document.querySelector('#n-ay').innerText") == "Help" and p.js("return new URL(document.querySelector('#n-ay').href).pathname") == "/help", "inglés: campo y ayuda")
    p.js("window.indice.abre('helicopter')"); p.settle(500); t = p.js("return document.querySelector('#ind').innerText"); chk("helicopter" in t and "No hay" not in t and "parecido" not in t, "inglés: sin resultados", t[:200]); p.js("window.indice.cierra()"); time.sleep(.5)
    p.js("await window.indice.ir('idioma')"); p.wait("document.documentElement.lang === 'es'", 10); chk(p.js("return document.documentElement.lang") == "es", "cambiar de idioma"); time.sleep(.5); chk(p.js("return new URL(document.querySelector('#n-ay').href).pathname") == "/es/ayuda", "«Ayuda» sigue en inglés")
    p.js("window.indice.ir('ayuda')", raise_=False); time.sleep(1); chk(p.js("return location.pathname", raise_=False) in ("/es/ayuda", "/es", "/"), "«Ayuda» no lleva a la ayuda", p.js("return location.pathname", raise_=False)); p.close()
if "enlace" in QUE:
    # de fuera y por primera vez: pregunta el modo, y después va. Sin galería encima
    for w, h, modo, k, ver in ((1366, 768, "full", "perfil", "document.querySelector('[data-sec=w-af]')?.open"), (1366, 768, "simple", "alas", "window.plane.parts.isOpen()"), (390, 844, "simple", "servos", "document.body.classList.contains('radio-on')"), (390, 844, "full", "bateria", "!!document.querySelector('#equipo.open')"), (1366, 768, "full", "aviones", "!!document.querySelector('#gal[open]')"), (1366, 768, "full", "tipo:biplane", "!!document.querySelector('#gal[open]')"), (1366, 768, "simple", "comunidad", "document.documentElement.classList.contains('sh-on')")):
        n = f"#ir={k} {w} {modo}"; p = Page(U + f"/workshop#ir={k}", w, h, mobile=w < 700, lang="es", ui=None, ask=True); chk(p.wait("document.querySelector('#s-modo[open]')", 60), f"{n}: no pregunta el modo"); time.sleep(.3); chk(not p.js("return !!document.querySelector('#gal[open]') || !!document.querySelector('.ind-marca')"), f"{n}: no espera a la respuesta")
        p.click(f"#s-modo [data-q={modo}]"); chk(p.wait(ver, 15), f"{n}: no llega"); chk(p.wait("document.querySelector('.ind-marca')", 6), f"{n}: no señala"); chk(p.js("return location.hash") == "", f"{n}: la dirección sigue sucia"); shot(p, f"ir_{k.replace(':', '_')}_{w}")
        time.sleep(1); chk(k in ("aviones", "tipo:biplane") or not p.js("return !!document.querySelector('#gal[open],#s-start[open]')"), f"{n}: la galería sale encima"); chk(p.js("return document.documentElement.classList.contains('simple')") == (modo == "simple"), f"{n}: no respeta el modo elegido"); chk(not p.errors, f"{n}: errores", p.errors[:3]); p.close()
    # con el taller abierto, con su avión, y con Comunidad encima; una clave que no existe no rompe nada
    p = abre(1366, 768, "full"); a = p.js("return window.plane.design().name"); p.js("location.hash = '#ir=cola'"); chk(p.wait("window.plane.parts.isOpen()", 10), "hashchange: no llega"); p.js("await window.shared.open('com')"); time.sleep(.5); p.js("location.hash = '#ir=datos'"); chk(p.wait("!document.documentElement.classList.contains('sh-on') && document.querySelector('#stats .ind-marca, #stats.ind-marca')", 10), "hashchange desde Comunidad")
    p.js("location.hash = '#ir=noexiste'"); time.sleep(.8); chk(p.js("return location.hash") == "" and p.js("return window.plane.design().name") == a and not p.errors, "clave que no existe", p.errors[:2]); p.close()
if "barra" in QUE:
    for lang in ("es", "en"):
        p = abre(1440, 800, "full", lang)
        for ui in ("full", "simple"):
            p.js(f"window.plane.simple.ui('{ui}')"); time.sleep(.3)
            for w in (1920, 1440, 1400, 1399, 1366, 1280, 1240, 1239, 1200, 1100, 1024, 1001, 1000, 900, 821):
                p.size(w, 760); time.sleep(.25)
                r = p.js("""const L = [...document.querySelectorAll('#bar>*:not(.grow),#bar>.grow>*')].filter((e) => e.getClientRects().length && e.offsetWidth > 1).map((e) => [e.id || e.className, e.getBoundingClientRect(), e.scrollWidth - e.clientWidth]).sort((a, b) => a[1].left - b[1].left), o = [];
                  for (let i = 0; i < L.length; i++) { if (L[i][1].right > innerWidth + .5) o.push('fuera ' + L[i][0]); if (i && L[i][1].left < L[i - 1][1].right - .5) o.push(L[i - 1][0] + ' pisa ' + L[i][0]); } const b = document.querySelector('#ind-b'), n1 = document.querySelector('#ind-b .n1'); if (!b.getClientRects().length) o.push('sin buscador'); if (n1.offsetWidth && n1.scrollWidth > n1.clientWidth) o.push('texto cortado'); return [o, b.offsetWidth, document.querySelector('#n-ay').offsetWidth]""")
                chk(not r[0], f"barra {lang} {ui} {w}", r); chk(w < 1280 or r[2] > 0, f"barra {lang} {ui} {w}: sin «Ayuda»", r); shot(p, f"barra_{lang}_{ui}_{w}")
        p.close()
print(f"{ok} bien, {mal} mal"); sys.exit(bool(mal))
