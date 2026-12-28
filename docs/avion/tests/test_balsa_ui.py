"""BALSA en la página (balsaui.js, balsa.css, simple.js, plans.js, foam3d.js, shop.js): Chrome sin ventana, como en docs/avion/specs/balsa_spec.md §9.5.
  .venv/bin/python docs/avion/tests/test_balsa_ui.py [--shots CARPETA] [--real] [prueba…]
Pruebas: reglas primera noes corte cambios compras avanzado pantallas novato ingles (cada una abre su Chrome; alrededor de un minuto). Sin nombres, todas.
Arranca su propio servidor en el 8174 (y lo cierra): el taller con la barra de la versión pública.
Sin --real, el cálculo es muestra.json (con las opciones del avión); con --real, el de mech3d/balsa*.py. No comprueba los archivos: eso es test_balsa_files.py."""
import glob
import io
import json
import os
import re
import subprocess
import sys
import time
import zipfile

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path[:0] = [HERE, ROOT]
PORT = int(os.environ.get("PUERTO", 8174))
YES7 = ["trainer", "trainer_low", "sport", "stol", "glider", "motoglider", "bush", "biplane", "bipe_aero"]


def designs(size="def"):
    return {os.path.basename(f)[:-5]: json.load(open(f, encoding="utf-8"))["designs"][size] for f in sorted(glob.glob(os.path.join(HERE, "designs", "*.json")))}


# ------------------------------------------------------------------------------------------------ servidor de la prueba
def serve(real):
    import uvicorn
    from fastapi import Body, FastAPI
    from fastapi.responses import HTMLResponse, JSONResponse, Response
    from app import balsa_api, server
    from mech3d import balsa
    S = {"n": 0, "slow": 0.0, "fail": 0}
    app = FastAPI()

    @app.get("/avion")
    def page():
        t = open(os.path.join(ROOT, "app/static/plane/index.html"), encoding="utf-8").read()
        t = re.sub(r'<nav class="modes".*?</nav>\s*(?:<span class="sep"></span>\s*)?', "", t, count=1, flags=re.S)      # (como app/public.py)
        return HTMLResponse(t.replace("</body>", '<script>window.M3D_COMMUNITY={"feedback":true,"donate":null,"wallets":true,"count":false}</script>'
                                      '<script type="module" src="/static/plane/shop.js"></script><script type="module" src="/static/plane/community.js"></script></body>'))

    @app.get("/_t")
    def ctl(slow: float = -1, fail: int = -1):
        if slow >= 0:
            S["slow"] = slow
        if fail >= 0:
            S["fail"] = fail
        return S

    @app.post("/api/plane/balsa")
    def plans(body: dict = Body(...)):
        S["n"] += 1
        time.sleep(S["slow"])
        if S["fail"]:
            S["fail"] -= 1
            return JSONResponse({"detail": "Fallo de prueba."}, 500)
        if real or not balsa.support(body)["ok"]:
            return Response(balsa.plans_json(body), media_type="application/json")
        j = json.load(open(os.path.join(HERE, "balsa/muestra.json"), encoding="utf-8"))
        j["balsa"] = balsa.balsa_params(body)
        return j
    if not real:
        @app.post("/api/plane/balsa/{ext}")
        def files(ext: str, kind: str = "", page: str = ""):
            if ext == "pdf":
                return Response(b"%PDF-1.4 prueba", media_type="application/pdf")
            if ext not in ("svg", "dxf"):
                return JSONResponse({"detail": "Este archivo todavía no está listo."}, 501)
            b = io.BytesIO()
            with zipfile.ZipFile(b, "w") as z:
                z.writestr(f"{kind}.{ext}", "prueba")
            return Response(b.getvalue(), media_type="application/zip")
    app.include_router(balsa_api.router)
    app.mount("/", server.app)
    uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="warning")


if "--servidor" in sys.argv:
    serve("--real" in sys.argv)
    sys.exit()

from ui_cdp import Page  # noqa: E402
import urllib.request  # noqa: E402

args = sys.argv[1:]
REAL = "--real" in args
SH = args[args.index("--shots") + 1] if "--shots" in args else None
WHAT = [a for i, a in enumerate(args) if not a.startswith("--") and (i == 0 or args[i - 1] != "--shots")]
URL = f"http://127.0.0.1:{PORT}/avion"
ok = bad = 0
p = None
if SH:
    os.makedirs(SH, exist_ok=True)


def chk(c, msg):
    global ok, bad
    ok, bad = ok + bool(c), bad + (not c)
    if not c:
        print("  MAL", msg, flush=True)
    return bool(c)


def ctl(**k):
    return json.load(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/_t?" + "&".join(f"{a}={b}" for a, b in k.items())))


def js(c):
    return p.js("return " + c)


def settle(ms=350):
    p.settle(ms)


def page(w, h, lang="es", ui=None):
    global p
    if p:
        p.close()
    p = Page(URL, w, h, mobile=w < 1000, lang=lang, ui=ui)
    chk(p.wait("window.plane && window.plane.simple && window.shop && document.documentElement.classList.contains('s-ready')", 60), "la página no carga")
    settle()
    p.js("localStorage.setItem('mech3d.plane.ask', JSON.stringify({ until: 9e15, rnd: 9e15, pc: 1 })); return 1")                    # (sin la petición de donar en medio de la prueba)


def shot(n):
    if SH:
        time.sleep(0.4)
        p.shot(os.path.join(SH, n + ".png"))


def click(sel, ms=300):
    try:
        p.click(sel)
    except RuntimeError as e:
        return chk(False, str(e))
    settle(ms)
    return True


def ready(t=60):
    return chk(p.wait("window.plane.balsa.state().ready", t), f"no llegan las planchas: {js('window.plane.balsa.state()')}")


def pick_plane(first=True):
    """primera visita: elige el avión de la galería y deja abierta la ventana de tamaño y forma"""
    chk(p.wait("document.querySelector('.gal[open]')", 40), "la primera visita no abre la galería")
    settle()
    click(".gal .gfoot .big")
    chk(p.wait("document.querySelector('#s-start').open", 30), "no pregunta el tamaño")
    settle()


def clean(where):
    F = [f for f in p.failed if "/fold" not in f]                 # (el armado es de test_balsa_fold.py)
    E = [e for e in p.errors if "/fold" not in e]
    chk(not E, f"{where}: consola {E[:3]}")
    chk(not F, f"{where}: peticiones {F[:3]}")
    p.errors.clear()
    p.failed.clear()


# lo que se sale de la pantalla, lo tapado y los botones pequeños, dentro de `sel`
LOOK = r"""
const box = document.querySelector(SEL); if (!box) return ['no está ' + SEL];
const out = [], W = innerWidth, H = innerHeight;
for (const e of box.querySelectorAll('button,select,input,p,b,small,span,label,h3,h4,li')) {
  if (!e.offsetParent || e.closest('[hidden],details:not([open]),.vh')) continue; let r = e.getBoundingClientRect(); if (r.width < 1 || r.height < 1) continue;
  const n = (e.id || e.dataset.bal || e.dataset.s || e.dataset.fab || e.tagName) + ' «' + (e.textContent || e.value || '').trim().slice(0, 30) + '»';
  if (r.left < -1 || r.right > W + 1) out.push('se sale: ' + n + ' ' + Math.round(r.left) + '–' + Math.round(r.right));
  if (e.scrollWidth > e.clientWidth + 2 && getComputedStyle(e).overflowX !== 'visible' && e.clientWidth && !/SELECT|INPUT/.test(e.tagName)) out.push('cortado: ' + n);
  if (!e.matches('button,select,input') || e.type === 'range') continue;
  // un nombre con ayuda se toca en más sitio del que ocupa la letra: se mide el botón con ese margen (::after)
  const mas = e.matches('.u-lab') ? parseFloat(getComputedStyle(e, '::after').height) || 0 : 0;
  if (MIN && Math.max(r.height, mas) < MIN - 0.6 && e.type !== 'checkbox') out.push('bajo: ' + n + ' ' + Math.round(r.height));
  e.scrollIntoView({ block: 'center' }); r = e.getBoundingClientRect(); const t = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
  if (t && !(t === e || e.contains(t) || t.contains(e) || (e.labels && [...e.labels].some((l) => l.contains(t))))) out.push('tapado: ' + n + ' por ' + (t.id || t.className || t.tagName));
}
return [...new Set(out)];
"""


def look(sel, where, m=40):
    L = p.js(LOOK.replace("SEL", json.dumps(sel)).replace("MIN", str(m)))
    chk(not L, f"{where}: {L[:6]}")


# ------------------------------------------------------------------------------------------------ pruebas
def t_reglas():
    """la página y Python dicen lo mismo de los 36 tipos (los motivos de forma) y de los tamaños fuera de medida"""
    from mech3d import balsa
    page(1000, 700, ui="full")
    D = designs()
    n = 0
    for t, d in D.items():
        got = p.js(f"""const D = {json.dumps(d)}; const G = await import('/static/plane/geom.js?v=3'), d = G.fillDefaults(D); let r;
            for (let k = 0; k < 60; k++) {{ r = window.plane.balsa.check(d); const a = window.plane.airfoil(d.wing.airfoil); if (a.status !== 'loading' && !('approx' in a)) break; await new Promise((q) => setTimeout(q, 100)); }}
            await new Promise((q) => setTimeout(q, 60)); r = window.plane.balsa.check(d); return r;""")
        want = balsa.support(d)
        a, b = [w["code"] for w in got["why"]], [w["code"] for w in want["why"]]
        n += got["ok"]
        chk(sorted(a) == sorted(b), f"{t}: página {a}, Python {b}")
    chk(n == 37, f"en la página salen {n} de 37")
    for s in (300, 2600):
        d = json.loads(json.dumps(D["trainer"]))
        d["wing"]["span"] = s
        r = p.js(f"const G = await import('/static/plane/geom.js?v=3'); return window.plane.balsa.check(G.fillDefaults({json.dumps(d)}))")
        chk(not r["ok"] and [w["code"] for w in r["why"]] == ["span"], f"{s} mm: {r}")
    print(f"  reglas: {len(D)} tipos comparados, salen {n}")
    clean("reglas")


def t_primera():
    """visita nueva en el teléfono → balsa → prueba → respuestas → ZIP → armarlo"""
    page(390, 844)
    pick_plane()
    look("#s-start", "ventana de tamaño")
    shot("1_elegir_390")
    ctl(slow=1.2)
    click("#s-start [data-m=balsa]", 500)
    chk(js("window.plane.method()") == "balsa" and js("window.plane.simple.state().stage") == 2 and not js("document.querySelector('dialog[open]')"), "no pasa a «Hacerlo» en balsa")
    chk(js("!document.querySelector('#bal-wait').hidden"), "mientras calcula no sale el cartel")
    shot("2_calculando_390")
    ctl(slow=0)
    ready()
    settle(600)
    chk(js("window.plane.balsa.state().shown && document.querySelector('#bal-wait').hidden"), "no se ve la estructura")
    chk("Beta" in js("document.querySelector('.s-body').textContent"), "falta el aviso Beta")
    look("#simple", "paso 2")
    js("document.querySelector('.s-body').scrollTop = 0")
    shot("3_hacerlo_390")
    # las planchas
    click("[data-bal=sheets]", 500)
    chk(js("window.plane.plansView().open") and js("document.querySelectorAll('#pl-svg .sheet').length") == js("window.plane.balsa.state().sheets"), "no se ven todas las planchas")
    look("#plans .pl-bar", "barra de las planchas")
    shot("4_planchas_390")
    r = p.rect('#pl-svg .sheet[data-s="4"]')
    p.click_xy(r[0], r[1])
    settle(400)
    chk(js("document.querySelector('#pl-sheet').value") == "4", "tocar una plancha no la acerca")
    shot("5_plancha_390")
    click("#plans [data-pl='3d']")
    chk(not js("window.plane.plansView().open"), "«Ver en 3D» no vuelve")
    # la prueba: se escribe la medida y se toca la ranura sin salir antes del campo
    n0 = ctl()["n"]
    k = js("document.querySelector('#bal-row').dataset.k")
    click("#bal-row")
    p.type("91")
    click('[data-bal=slot][data-v=D]')
    chk(js("!!document.querySelector('.bal-bad')") and not js("window.plane.design().balsa.coupon"), "91 mm debería pedir otra medida")
    click("#bal-row", 100)
    js("document.querySelector('#bal-row').select()")
    p.type("98,4")
    click('[data-bal=slot][data-v=E]', 700)
    chk(js(f"JSON.stringify((window.plane.design().balsa.coupon || {{}})['{k}'])") == '["E",98.4]', f"la respuesta no queda: {js('window.plane.design().balsa')}")
    ready()
    chk(ctl()["n"] > n0, "con la respuesta no se rehacen las piezas")
    q = js("window.plane.balsa.plans().then((x) => x.balsa.kerf)")
    chk(q[re.match(r"[a-z]+", k)[0]] == 0.16, f"kerf {q}")
    js("document.querySelector('.bal-card').scrollIntoView()")
    shot("6_prueba_390")
    # descargas: se mira el nombre del archivo
    p.js("window._dl = []; document.addEventListener('click', (e) => { const a = e.target.closest && e.target.closest('a[download]'); if (a) { window._dl.push(a.download); e.preventDefault(); } }, true); return 1")
    if not REAL:
        click('[data-bal=get][data-v=test]', 600)
        click(".s-foot .primary", 700)
        chk(js("window._dl.join()") == "Entrenador_1_m_prueba_svg.zip,Entrenador_1_m_laser_svg.zip", f"descargas {js('window._dl')}")
        # el aviso no tapa el botón principal ni las pestañas
        chk(js("[...document.querySelectorAll('.s-foot .primary, .s-tabs button')].every((e) => { const r = e.getBoundingClientRect(), t = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2); return e === t || e.contains(t); })"), "el aviso tapa botones")
        shot("7_descargado_390")
    # armarlo
    click(".s-tabs [data-v='3']", 700)
    look("#simple", "paso 3")
    js("document.querySelector('.s-body').scrollTop = 0")
    shot("8_armarlo_390")
    click("[data-bal=steps]")
    chk(js("document.querySelectorAll('.bal-steps li').length") > 8, "no salen los pasos en texto")
    chk(js("!!document.querySelector('#simple [data-s=servos]')"), "en balsa falta «Ver servos» (dónde va cada uno, acostado o de pie)")
    click(".s-foot .primary", 1500)
    chk(js("document.body.classList.contains('fold-on')") or js("!!document.querySelector('.bal-steps')"), "«Armar» no enseña nada")
    clean("primera")


def t_noes():
    """aviones que no salen: motivo, arreglo de un toque y lo más parecido que sí"""
    page(360, 640)
    pick_plane()
    p.js("window.plane.chooseType('triplane'); return 1")
    settle(600)
    p.js("document.querySelector('#s-start [data-z]').click(); return 1")
    settle(500)
    p.js("window.plane.parts.set('engines', 'edf'); return 1")
    settle(700)
    look("#s-start", "ventana con «aún no»")
    click("#s-start [data-m=balsa]")
    chk(js("document.querySelector('#bal-no').open") and js("window.plane.method()") == "print3d", "tocar «aún no» debe explicar, no cambiar")
    chk("todavía no sale" in js("document.querySelector('#bal-no').textContent") and js("document.querySelectorAll('#bal-no [data-bal=part]').length") >= 1 and js("document.querySelectorAll('#bal-no [data-bal=yes]').length") == 1, "tarjeta sin motivo o sin alternativa")
    look("#bal-no", "tarjeta «aún no»")
    shot("no_biplano_360")
    click("#bal-no [data-bal=part]", 900)
    chk(js("window.plane.method()") == "balsa" and js("window.plane.simple.state().stage") == 2 and not js("document.querySelector('dialog[open]')"), "elegir uno que sí no sigue adelante")
    ready()
    # tamaño: el arreglo lo da el cálculo. El planeador pequeño no sale; el botón lo deja en uno que sí
    p.js("window.plane.simple.stage(1); window.plane.chooseType('glider', 1000); return 1")
    chk(p.wait("document.querySelector('#simple [data-bal=fix]')", 30), "el planeador de 1 m no ofrece otro tamaño")
    chk(js("window.plane.method()") == "balsa", "no debe caer a la impresora")
    look("#simple", "«aún no» en el panel")
    shot("no_planeador_360")
    click("#simple [data-bal=fix]", 900)
    ready()
    from mech3d import balsa
    d = js("window.plane.design()")
    chk(balsa.support(d)["ok"], f"tras el arreglo ({d['wing']['span']} mm) sigue sin salir")
    # demasiado pequeño, desde impresora 3D: la tarjeta pregunta al cálculo
    p.js("window.plane.method('print3d'); window.plane.chooseType('trainer', 600); return 1")
    settle(700)
    click("#simple [data-s=balsa]")
    chk(p.wait("document.querySelector('#bal-no [data-bal=fix],#simple [data-bal=fix]')", 40), "sin botón de tamaño")
    shot("no_pequeno_360")
    click("#bal-no [data-bal=fix]" if js("!!document.querySelector('#bal-no[open]')") else "#simple [data-bal=fix]", 900)
    chk(js("window.plane.method()") == "balsa", "tras arreglar el tamaño no queda en balsa")
    ready()
    chk(balsa.support(js("window.plane.design()"))["ok"], "el tamaño ofrecido no sale")
    # hidroavión de flotadores: sale tal como viene
    p.js("window.plane.method('print3d'); window.plane.chooseType('floatplane'); return 1")
    settle(700)
    click("#simple [data-s=balsa]", 900)
    ready()
    chk(js("window.plane.design().gear.kind") == "floats", "ha perdido los flotadores")
    clean("noes")


def t_corte():
    """máquina, cama propia, medidas de la madera, cúter; y lo que se guarda para el próximo avión"""
    page(390, 844)
    pick_plane()
    click("#s-start [data-m=balsa]", 500)
    ready()
    sel = lambda q, v: (p.js(f"const e = document.querySelector('{q}'); e.value = '{v}'; e.dispatchEvent(new Event('change', {{ bubbles: true }})); return 1"), settle(500))
    b = lambda: js("window.plane.design().balsa")
    p.js("window.plane.live().balsa.coupon = { balsa2: ['D', 98.5] }; window.plane.live().balsa.real = { ply3: 2.9 }; return 1")
    sel("#bal-machine", "xs1")
    chk(b()["machine"] == "xs1" and "coupon" not in b() and b()["real"] == {"ply3": 2.9}, f"otra máquina: {b()}")
    sel("#bal-machine", "own")
    sel("#bal-bed0", "20" if b()["units"] == "in" else "500")
    chk(b()["bed"][0] == (508 if b()["units"] == "in" else 500), f"cama propia {b()}")
    look("#simple", "cama propia")
    sel("#bal-machine", "service")
    chk("sin compensar" in js("document.querySelector('.bal-card').textContent"), "taller: falta decir que va sin compensar")
    click("[data-bal=wood]")
    p.wait("(document.querySelector('[data-bal=units]') || {}).offsetWidth > 0", 8)
    for u, tb in (("mm", [1000, 100]), ("in", [915, 100])):
        click(f"[data-bal=units][data-v={u}]", 500)
        chk(b()["units"] == u and b()["table"] == tb, f"{u}: {b()}")
    sel("#bal-table", "915x75")
    chk(b()["table"] == [915, 75], f"tabla {b()}")
    look("#simple", "medidas de la madera")
    ready()
    click("[data-bal=cut][data-v=knife]", 500)
    ready()
    chk(b()["cut"] == "knife" and "lantillas" in js("document.querySelector('.s-foot .primary').textContent") and not js("!!document.querySelector('.bal-test')"), "cúter")
    look("#simple", "cúter")
    js("document.querySelector('.s-body').scrollTop = 0")
    shot("cuter_390")
    p.js("window.plane.chooseType('sport'); return 1")
    settle(800)
    chk(js("window.plane.method()") == "balsa" and b()["cut"] == "knife" and b()["table"] == [915, 75], f"otro avión pierde tu máquina: {b()}")
    ready()
    # cancelar, fallo y reintentar
    ctl(slow=3)
    p.js("window.plane.set('wing.span', 1050); return 1")
    chk(p.wait("!document.querySelector('#bal-wait').hidden", 10), "sin cartel de espera")
    click("#bal-wait [data-bal=cancel]", 300)
    chk("Cancelado" in js("document.querySelector('#bal-wait').textContent") and not js("window.plane.balsa.state().busy"), "cancelar no para")
    ctl(slow=0, fail=1)
    click("#bal-wait [data-bal=again]", 700)
    chk("Fallo de prueba" in js("document.querySelector('#bal-wait').textContent"), "no dice el motivo del fallo")
    shot("fallo_390")
    p.errors.clear()
    p.failed.clear()
    click("#bal-wait [data-bal=again]", 500)
    ready()
    clean("corte")


def t_cambios():
    """ir a foamboard e impresora y volver sin perder nada; enlace para compartir; deshacer"""
    page(1366, 768, ui="full")
    p.js("window.plane.gallery.close(); window.plane.chooseType('trainer'); return 1")
    settle(700)
    click("#fab-sel [data-fab=balsa]", 500)
    ready()
    n = js("window.plane.balsa.state().sheets")
    p.js("window.plane.live().balsa.coupon = { balsa2: ['E', 98.4], 'balsa1.5': ['D', 98.5] }; return 1")
    before = js("window.plane.design()")
    for m in ("foamboard", "print3d", "foamboard", "balsa", "print3d", "balsa"):
        click(f"#fab-sel [data-fab={m}]", 700)
        chk(js("window.plane.method()") == m, f"no cambia a {m}")
        if m == "foamboard":
            p.js("window.plane.plansView({ open: true }); return 1")
            chk(p.wait("window.plane.plansView().open && window.plane.plansView().sheets > 0 && window.plane.plansView().sheets < 12 && !window.plane.plansView().loading", 60), "foamboard no enseña sus planos")
            chk(js("document.querySelector('.pl-t').textContent") == "Planos" and "Planos" in js("document.querySelector('#b-export-top').textContent"), "foamboard con textos de balsa")
            p.js("window.plane.plansView({ open: false }); return 1")
            chk(js("window.plane._view.G.alt.children.every((m) => !/^b_/.test(m.userData.group)) && window.plane._view.G.alt.children.length > 3"), "en foamboard queda la estructura de balsa")
        elif m == "print3d":
            chk(not js("window.plane._view.altOn") and "Piezas" in js("document.querySelector('#b-export-top').textContent") and not js("document.body.classList.contains('balsa')"), "impresora con restos de balsa")
        else:
            ready()
            chk(js("window.plane.balsa.state().shown") and js("window.plane.balsa.state().sheets") == n and js("window.plane._view.G.alt.children.some((m) => m.userData.group === 'b_ply')"), "al volver a balsa no está la estructura")
            chk("Archivos" in js("document.querySelector('#b-export-top').textContent"), "botón de arriba")
    after = js("window.plane.design()")
    chk(after["balsa"] == before["balsa"] and after["wing"] == before["wing"], f"se perdió algo: {after['balsa']}")
    h = js("window.plane.simple.link()")
    p.js(f"window.plane.method('print3d'); location.hash = {json.dumps(h)}; return 1")
    settle(1200)
    chk(js("window.plane.method()") == "balsa" and js("window.plane.design().balsa.coupon") == before["balsa"]["coupon"], f"el enlace pierde la balsa: {js('window.plane.design().balsa')}")
    p.js("window.plane.set('wing.span', 1100); return 1")
    settle(300)
    p.js("window.plane.undo(); return 1")
    settle(600)
    ready()
    chk(js("window.plane.design().wing.span") == 1000, "deshacer")
    clean("cambios")


def t_compras():
    """«Lista de compra»: madera, contrachapado, CA, lámina y carbono; nada de filamento ni foamboard. Reglas de Amazon"""
    page(390, 844)
    pick_plane()
    click("#s-start [data-m=balsa]", 500)
    ready()
    for units in ("mm", "in"):
        p.js(f"window.plane.live().balsa.units = '{units}'; window.plane.balsa.refresh(); return 1")
        settle(500)
        ready()
        for tier in (0, 1, 2):
            K = js(f"window.shop.kit({tier})")
            cats = {x["cat"] for x in K}
            chk({"balsa", "ply", "ca", "epoxy", "film", "rod", "strip"} <= cats and not cats & {"plastic", "foam", "glue", "spar"}, f"{units} nivel {tier}: {cats}")
            keys = [x.get("key") or x["cat"] for x in K]
            chk(len(keys) == len(set(keys)), f"casillas repetidas {keys}")
            chk(all(x["q"] and "undefined" not in x["name"] + x["q"] + (x["why"] or "") and "NaN" not in x["q"] for x in K), f"textos rotos {[x['q'] for x in K]}")
            if tier == 0:
                print(f"  {units}:", " | ".join(f"{x['qty']}× {x['name']}" for x in K if x["group"] == "build"))
    click(".s-tabs [data-v='3']", 600)
    h = js("[...document.querySelectorAll('#simple .sh a')].map((a) => [a.href, a.rel, a.textContent])")
    chk(len(h) > 12 and all("tag=" in a and "sponsored" in r and "enlace pagado" in t for a, r, t in h), f"enlaces {h[:2]}")
    chk("As an Amazon Associate I earn from qualifying purchases." in js("document.querySelector('#simple .sh').textContent"), "falta el aviso de Amazon")
    js("document.querySelector('#simple [data-shop=have][data-v^=balsa]').scrollIntoView({ block: 'center' })")
    shot("compras_390")
    click("#simple [data-shop=have][data-v^=balsa]")
    chk(js("document.querySelectorAll('#simple .sh-i.ok').length") == 1, "la casilla «Lo tengo» marca más de una")
    look("#simple .sh", "compras", 0)
    for m, c in (("print3d", "plastic"), ("foamboard", "foam")):
        p.js(f"window.plane.method('{m}'); return 1")
        settle(500)
        cats = js("window.shop.kit().map((x) => x.cat)")
        chk(c in cats and "balsa" not in cats, f"{m}: {cats}")
    clean("compras")


def t_avanzado():
    """Avanzado en el computador: barra, pasos «Madera» y «Planchas», visor, lista, ajuste fino"""
    page(1366, 768, ui="full")
    p.js("window.plane.gallery.close(); window.plane.chooseType('trainer'); return 1")
    settle(700)
    for w in (1920, 1366, 1280, 1024):
        p.size(w, 768)
        settle(200)
        for m in ("print3d", "balsa"):
            p.js(f"window.plane.method('{m}'); return 1")
            settle(300)
            chk(js("document.querySelector('#bar').getBoundingClientRect().height") < 60, f"{w}, {m}: la barra ya no cabe en una línea")
            chk(js("document.querySelector('#ui-sw').getBoundingClientRect().right") <= w, f"{w}, {m}: la barra se sale")
    p.js("window.plane.method('print3d'); return 1")
    p.size(1366, 768)
    look("#bar", "barra 1366", 0)
    click("#fab-sel [data-fab=balsa]", 500)
    ready()
    T = js("document.querySelector('#stats').textContent")
    chk("Peso de la madera" in T and "Planchas para cortar" in T and "Piezas para imprimir" not in T, "«Datos» habla del avión impreso")
    click("#steps [data-step='3']", 500)
    chk(js("document.querySelectorAll('.bal-tab tr').length") >= 6, "tabla de medidas de la madera")
    chk(js("[...document.querySelectorAll('.bal-tab tr')].every((r) => (r.querySelector('.u-lab') || { dataset: {} }).dataset.tip)"), "una medida sin su ayuda")
    n = p.js("return (await window.plane.balsa.plans()).warnings_detail.filter((w) => !/^Sin tren/.test(w.msg)).length")
    chk(js("document.querySelectorAll('#step-body [data-sec=bb-warn] .bal-w').length") == n and js("!!document.querySelector('#step-body [data-sec=bb-warn]')") == (n > 0), f"notas: hay {n}")
    shot("avanzado_madera_1366")
    click("#steps [data-step='4']", 700)
    chk(js("window.plane.plansView().open"), "«Planchas» no abre el visor")
    look("#left", "panel de planchas", 0)
    shot("avanzado_planchas_1366")
    p.js("document.querySelectorAll('#step-body details').forEach((d) => { d.open = true; }); return 1")
    settle(300)
    click("#bal-list .fpi:nth-child(4)", 500)
    chk(js("window.plane.plansView().selected") and js("!document.querySelector('#pl-card').hidden"), "elegir en la lista no enseña la pieza")
    shot("avanzado_pieza_1366")
    p.js("const e = document.querySelector('[data-balf^=\"kerf.balsa\"]'); e.value = '0.2'; e.dispatchEvent(new Event('change', { bubbles: true })); return 1")
    settle(700)
    ready()
    chk(js("window.plane.design().balsa.kerf.balsa") == 0.2 and js("document.querySelector('[data-balf^=\"kerf.balsa\"]').value") == "0.2", "kerf a mano")
    if not REAL:
        p.js("window._dl = []; document.addEventListener('click', (e) => { const a = e.target.closest && e.target.closest('a[download]'); if (a) { window._dl.push(a.download); e.preventDefault(); } }, true); return 1")
        for v in ("svg", "plan", "dxf", "templates"):
            click(f"#step-body [data-bal=get][data-v={v}]", 500)
        click("#b-export-top", 500)
        chk(len(js("window._dl")) == 5 and js("window._dl[0] === window._dl[4]"), f"descargas {js('window._dl')}")
    click("#fab-sel [data-fab=print3d]", 500)
    p.js("window.plane.chooseType('triplane'); window.plane.parts.set('engines', 'edf'); return 1")
    settle(800)
    chk(js("!!document.querySelector('#fab-sel [data-fab=balsa].no small')"), "la barra no dice «aún no»")
    chk(js("document.querySelector('#bar').getBoundingClientRect().height") < 60, "con «aún no» la barra no cabe")
    click("#fab-sel [data-fab=balsa]")
    chk(js("document.querySelector('#bal-no').open"), "la barra no explica por qué no")
    shot("avanzado_no_1366")
    click("#bal-no [data-bal=close]")
    clean("avanzado")


def t_pantallas():
    """Avanzado y Simple en teléfonos y tableta: la barra cabe en una fila, nada tapado ni fuera de la pantalla"""
    page(360, 640, ui="full")
    p.js("window.plane.gallery.close(); window.plane.chooseType('trainer'); return 1")
    settle(700)
    click("#fab-sel [data-fab=balsa]", 500)
    ready()
    for w, h in ((360, 640), (390, 844), (844, 390), (768, 1024), (1024, 768)):
        p.size(w, h, w < 1000)
        for step in ("wing", "balsa-build", "balsa-files"):
            p.js(f"window.plane.stepId('{step}'); return 1")
            settle(500)
            R = js("[...document.querySelectorAll('#bar button')].filter((e) => e.offsetParent && !e.closest('#ui-sw,.mpanel')).map((e) => { const r = e.getBoundingClientRect(); return [e.id || e.dataset.fab || e.className, r.left, r.right, r.top] })")
            chk(all(q[1] >= -0.5 and q[2] <= w + 0.5 for q in R) and max(q[3] for q in R) - min(q[3] for q in R) < 12, f"{w}×{h}: la barra no cabe en una fila: {[(q[0], round(q[1]), round(q[2]), round(q[3])) for q in R]}")
            if step != "wing":
                look("#step-body", f"{w}×{h} {step}", 40 if w < 1000 else 0)
            js("(document.querySelector('#step-body').scrollTop = 0)")
            if step != "balsa-build" and w != 768:
                shot(f"avanzado_{step}_{w}x{h}")
    p.js("window.plane.simple.ui('simple'); return 1")
    for w, h in ((844, 390), (360, 640), (768, 1024), (1366, 768)):
        p.size(w, h, w < 1000)
        for s in (1, 2, 3):
            p.js(f"window.plane.simple.stage({s}); return 1")
            settle(500)
            look("#simple", f"Simple {w}×{h} paso {s}", 0 if w > 1000 else 40)
            js("(document.querySelector('.s-body').scrollTop = 0)")
            shot(f"simple{s}_{w}x{h}")
    clean("pantallas")


def t_novato():
    """lo que encontró la revisión como persona nueva (23 dic): textos cortados al armar, el equilibrio de otro avión, pulgadas dobles.
    (textContent devuelve el español aunque se vea en inglés: i18n.js; lo que se ve es innerText)"""
    page(360, 640, lang="en")
    pick_plane()
    click("#s-start [data-m=balsa]", 500)
    ready()
    p.js("window.plane.simple.stage(2); return 1")
    settle(500)
    if REAL:                                                    # (la muestra va en milímetros)
        T0 = js("document.querySelector('.s-body').innerText")
        chk("″″" not in T0 and "″ balsa" in T0, f"pulgadas mal escritas en inglés: {T0[:400]}")
    chk(js("document.querySelector('#bal-row').placeholder") == "98.5", "el ejemplo de la fila va con punto en inglés")
    chk(js("(() => { const b = document.querySelector('.bal-beta').getBoundingClientRect(), s = document.querySelector('.s-body').getBoundingClientRect(); return b.top >= s.top - 1 && b.bottom <= s.bottom + 1; })()"), "«Beta» no se ve al entrar")
    click("[data-bal=cut][data-v=knife]", 500)
    ready()
    settle()
    chk("test piece" not in js("document.querySelector('.bal-beta').innerText"), "con cúter no hay prueba que descargar")
    click("[data-bal=cut][data-v=laser]", 500)
    ready()
    # «Equilibrio» y «Datos de vuelo» hablan del avión de madera
    B = p.js("const b = window.plane.balance(), s = await window.plane.balsa.plans(); return [b.M, s.summary.mass_total_g, b.xBest, (s.summary.mass_items.find((q) => q.name === 'Batería') || {}).x]")
    if REAL:
        chk(abs(B[0] - B[1]) < 1 and abs(B[2] - B[3]) < 0.2, f"equilibrio de otro avión: {B}")
    # armar: en 360 × 640 se lee el paso entero y las flechas quedan a mano
    if REAL:
        p.js("window.plane.simple.stage(3); return 1")
        settle(500)
        click(".s-foot .primary", 300)
        chk(p.wait("window.plane.fold.state().open && !window.plane.fold.state().loading", 40), "no abre el armado")
        n, cut = js("window.plane.fold.state().steps"), []
        for k in range(1, n + 1):
            q = p.js("const e = document.querySelector('#fd-stepsel'); e.value = %d; e.dispatchEvent(new Event('change', { bubbles: true })); await new Promise((r) => setTimeout(r, 120)); const t = document.querySelector('.fd-tx'), b = document.querySelector('.fd-bottom').getBoundingClientRect(), x = document.querySelector('.fd-bottom [data-f=next]').getBoundingClientRect(); return [t.scrollHeight - t.clientHeight, b.height, x.bottom <= innerHeight && x.height >= 40, (document.querySelector('.fd-bottom').innerText.match(/.{0,20}[{}¿¡áéíóúñ].{0,20}/) || [''])[0]];" % k)
            if q[0] > 2 or q[1] > 400 or not q[2] or q[3]:
                cut.append((k, q))
        chk(not cut, f"pasos cortados, tapados o sin traducir: {cut}")
        click(".fold [data-f=close]", 500)
    # un avión que no sale: ni se pide el armado ni se ofrece comprar
    p.failed.clear()
    p.js("window.plane.chooseType('triplane'); window.plane.parts.set('engines', 'edf'); return 1")
    settle(600)
    p.js("window.plane.simple.stage(2); return 1")
    settle(5600)
    chk(not [f for f in p.failed if "/fold" in f], f"pide el armado de un avión que no sale: {p.failed}")
    chk(not js("!!document.querySelector('#simple [data-shop=open]')"), "ofrece comprar para un avión que no sale")
    clean("novato")


def t_ingles():
    """en inglés: nada sin traducir, y cabe"""
    page(390, 844, lang="en")
    pick_plane()
    misses = {}

    def scan(where):
        settle(400)
        for a, _ in js("i18n.misses().map(([a, b]) => [a, b])"):
            misses.setdefault(a, where)
        js("i18n.engine().clearMisses()")
    scan("elegir")
    p.js("window.plane.chooseType('triplane'); window.plane.parts.set('engines', 'edf'); return 1")
    settle(600)
    p.js("window.plane.balsa.pick(); return 1")
    scan("aún no")
    look("#bal-no", "tarjeta en inglés")
    shot("en_no_390")
    click("#bal-no [data-bal=close]")
    p.js("window.plane.chooseType('trainer'); return 1")
    settle(600)
    p.js("document.querySelector('#s-start [data-z]:nth-child(2)').click(); return 1")
    settle(500)
    look("#s-start", "elegir en inglés")
    shot("en_elegir_390")
    click("#s-start [data-m=balsa]", 500)
    ready()
    scan("hacerlo")
    look("#simple", "paso 2 en inglés")
    js("document.querySelector('.s-body').scrollTop = 0")
    shot("en_hacerlo_390")
    click("[data-bal=wood]")
    click("[data-bal=sheets]", 500)
    scan("planchas")
    click("[data-bal=cut][data-v=knife]", 500)
    ready()
    scan("cúter")
    p.js("window.plane.simple.stage(3); return 1")
    settle(400)
    click("[data-bal=steps]")
    scan("armarlo")
    look("#simple", "paso 3 en inglés")
    shot("en_armarlo_390")
    p.js("window.plane.simple.ui('full'); return 1")
    for s in ("balsa-build", "balsa-files"):
        p.js(f"window.plane.stepId('{s}'); return 1")
        settle(400)
        p.js("document.querySelectorAll('#step-body details').forEach((d) => { d.open = true; }); return 1")
        scan(s)
        look("#step-body", f"{s} en inglés")
        shot(f"en_{s}_390")
    m = json.load(open(os.path.join(HERE, "balsa/muestra.json"), encoding="utf-8"))                  # (los nombres de piezas y avisos los traduce quien los escribe: aquí sólo la página; \ue1xx es donde había un icono o una negrita)
    theirs = {x["name"] for x in m["parts"] + m["sticks"]} | set(m["warnings"]) | {"clarky-il"}
    M = {k: v for k, v in misses.items() if re.sub(r"[\ue100-\ue1ff\u00a0]", " ", k).strip() not in theirs}
    chk(not M, f"{len(M)} textos sin traducir: {[ascii(k)[:90] for k in M][:60]}")
    clean("inglés")


T = {k[2:]: v for k, v in list(globals().items()) if k.startswith("t_")}
if __name__ == "__main__":
    try:
        ctl()
        sys.exit(f"El puerto {PORT} ya está ocupado: ¿hay otra copia de esta prueba en marcha?")
    except OSError:
        pass
    srv = subprocess.Popen(["nice", "-n", "15", sys.executable, os.path.abspath(__file__), "--servidor", *(["--real"] if REAL else [])], cwd=ROOT)
    try:
        for _ in range(150):
            try:
                ctl()
                break
            except OSError:
                time.sleep(0.2)
        for w in WHAT or list(T):
            t0 = time.time()
            print("·", w, flush=True)
            try:
                ctl(slow=0, fail=0)
                T[w]()
            except Exception as e:
                chk(False, f"{w}: {type(e).__name__}: {str(e)[:600]}")
            print(f"  {time.time() - t0:.0f} s", flush=True)
    finally:
        if p:
            p.close()
        srv.terminate()
        srv.wait(10)
    print(f"{ok} bien, {bad} mal")
    sys.exit(bool(bad))
