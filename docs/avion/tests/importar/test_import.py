#!/usr/bin/env python3
"""«Abrir un modelo 3D» de punta a punta, en Chrome sin ventana y con la web pública de verdad. Hace sus muestras, arranca su servidor y lo cierra.
    python3 test_import.py [--raiz CARPETA] [--puerto 8240] [--a-la-vez 6] [--capturas CARPETA] [--sin-gpu] [parte…]
--raiz: el árbol que se prueba (la copia de al lado, o el proyecto ya con los ganchos). Sin partes, todas; cada una abre su Chrome y tarda un minuto o menos.
Recorridos: impresora · piezas · foam · foam_navegador (planos hechos por el navegador: necesita internet) · balsa · compartir · cambiar · modos · idiomas · roto · pesos · textos
Ventana y guía (e3/test_ui.py): entradas · flujo · guia · privado · fugas · teclado · malos · primera · grande · tallas:<ancho>x<alto>:<es|en>:<simple|full>
Otros navegadores del sistema: firefox · webkit (el motor de Safari)"""
import concurrent.futures as cf, json, os, re, shutil, subprocess, sys, tempfile, time, urllib.request, zipfile
HERE = os.path.dirname(os.path.abspath(__file__)); sys.dont_write_bytecode = True; sys.path.insert(0, os.path.join(HERE, "e3"))
TALLAS = [f"tallas:{w}:{l}:{u}" for w, l, u in (("360x640", "es", "simple"), ("360x640", "en", "full"), ("390x844", "es", "full"), ("390x844", "en", "simple"), ("768x1024", "es", "simple"), ("768x1024", "en", "full"), ("1280x800", "es", "full"), ("1280x800", "en", "simple"), ("844x390", "es", "simple"))]
OWN = "impresora piezas foam foam_navegador balsa compartir cambiar modos idiomas roto pesos textos".split(); UI = "entradas flujo guia privado fugas teclado malos primera grande".split(); ELSE = ["firefox", "webkit"]
NOW = "const d=plane.design();return {n:d.name,t:(d.assist||{}).type,s:Math.round(d.wing.span),m:plane.method(),st:plane.simple.state().stage}"
B_READY = "(()=>{const s=window.planeImport.state();return s.scr==='B'&&(s.res&&s.res.like||s.bad)&&document.querySelector('#imp-b')&&document.querySelector('#imp-b').children.length&&document.querySelector('#imp-busy').hidden})()"


def parts():
    """las partes que corren aquí dentro (el resto las lleva e3/test_ui.py)"""
    from base import Pg, URL, M, G, S, click, end, files, key, kill, load, ok, page, seen, shot, ver_guia; import glob
    ROOT = os.environ["IMP_RAIZ"]; BASE = URL.split("/workshop")[0]; SERVER = BASE + "/workshop?engine=server"; READY = "window.plane.ready()"
    ls = lambda p, k: json.loads(p.js(f"return localStorage.getItem({json.dumps(k)})||'null'"))
    design = lambda p: p.js("return JSON.stringify(window.plane.design())")
    toast = lambda p: p.js("return [...document.querySelectorAll('#toasts .toast')].map(e=>e.innerText).join(' | ')")
    dialogs = lambda p: p.js("return [...document.querySelectorAll('dialog[open]')].map(e=>e.id).join()")

    def clean(p, n=""): p.pump(); ok(f"consola limpia {n}", not p.errors and not p.failed, (p.errors[:4], p.failed[:4]))
    def downloads(p): p.dir = tempfile.mkdtemp(prefix="imp-baja-"); p.ws.call("Browser.setDownloadBehavior", behavior="allow", downloadPath=p.dir)
    def got(p, ext, t=120):
        t0 = time.time()
        while time.time() - t0 < t:
            L = [f for f in os.listdir(p.dir) if f.lower().endswith(ext)]
            if L and not [f for f in os.listdir(p.dir) if f.endswith(".crdownload")]: return os.path.join(p.dir, max(L, key=lambda f: os.path.getmtime(os.path.join(p.dir, f))))
            p.pump(); time.sleep(.2)
    def done(p): d = getattr(p, "dir", None); kill(p); d and shutil.rmtree(d, ignore_errors=True)
    def toB(p): click(p, "#imp [data-a=like]"); return p.wait(B_READY, 60)
    def use(p): click(p, "#imp [data-a=use]"); r = p.wait("window.planeImport.guide()&&!window.planeImport.state().open", 20); time.sleep(.6); p.wait(READY, 40); ver_guia(p); return r
    def make(p, f="caza_mm.stl"): return load(p, [f]) and toB(p) and use(p)
    def span(p, sel, v): p.js(f"const r=document.querySelector({json.dumps(sel)});r.value={v};r.dispatchEvent(new Event('input',{{bubbles:true}}));r.dispatchEvent(new Event('change',{{bubbles:true}}));return 1"); time.sleep(.7); p.wait(READY, 40)
    def again(p): p.ws.call("Page.reload"); time.sleep(1); r = p.wait("window.plane&&window.plane.simple&&document.documentElement.classList.contains('s-ready')&&document.querySelector('#f-model')&&window.plane.ready()", 90); time.sleep(.6); return r
    def chip(p, a):
        if not p.js("return !!document.querySelector('#imp-chip.open')"): click(p, "#imp-chip [data-c=more]")
        click(p, f"#imp-chip [data-c={a}]")

    def impresora():
        """teléfono, español, Simple: un OBJ torcido → ajustar → guía → parecido → editar → ZIP, y deshacer y recargar por el camino"""
        p = page(390, 844, lang="es", url=SERVER); downloads(p); first = design(p)
        try:
            secret = os.path.join(tempfile.gettempdir(), f"SecretoXYZ{os.getpid()}.obj"); shutil.copy(f"{M}/biplano.obj", secret); ok("abre un OBJ", load(p, [secret])); os.remove(secret); a = S(p); click(p, "#imp [data-v=up]"); ok("al ponerlo boca abajo se vuelve a medir así", p.wait("!window.planeImport.state().measuring", 30) and S(p)["M"]["R"] != a["M"]["R"]); click(p, "#imp [data-v=up]"); p.wait("!window.planeImport.state().measuring", 30); ok("y otra vez derecho: igual que al abrir", S(p)["M"]["ok"] and S(p)["M"]["layout"] == "biplane", S(p)["M"].get("layout"))
            span(p, "#imp-span", 900); ok("tamaño a mano", S(p)["span"] == 900); shot(p, "r_impresora_1"); click(p, "#imp [data-a=guide]"); ok("guía sobre el avión de antes", p.wait("window.planeImport.guide()&&window.planeImport.guide().visible", 20) and design(p) == first); time.sleep(.6); shot(p, "r_impresora_2")
            chip(p, "like"); ok("de la guía al parecido", p.wait(B_READY, 60) and S(p)["res"]["like"][0] > .9, S(p).get("res")); p.js("document.querySelector('[data-q=gear]').open=true;return 1"); click(p, "[data-k=gear][data-v=taildragger]"); time.sleep(.3); p.wait(B_READY, 40); shot(p, "r_impresora_3"); use(p); n = p.js(NOW)
            ok("es el suyo, para impresora y en el paso 1", n["n"] == "Mi modelo" and n["s"] == 900 and n["m"] == "print3d" and n["st"] == 1, n); span(p, "#s-span", 1000); e = p.js(NOW); ok("se edita como cualquiera: 100 cm", e["s"] == 1000 and G(p)["span"] == 900, (e, G(p)))
            p.js("window.plane.set('wing.dihedral',5);return 1"); time.sleep(.5); two = design(p); p.js("document.querySelector('#b-undo').click();return 1"); time.sleep(.5); ok("deshacer un cambio suyo", p.js("return plane.design().wing.dihedral") != 5); p.js("document.querySelector('#b-redo').click();return 1"); time.sleep(.6); ok("y rehacerlo", design(p) == two)
            time.sleep(.8); g = G(p); ok("recargar", again(p)); ok("  el mismo avión y la misma guía", design(p) == two and p.wait("window.planeImport.guide()&&window.planeImport.guide().visible", 30) and G(p)["span"] == g["span"], (p.js(NOW), G(p)))
            click(p, '#simple .s-tabs [data-v="2"]'); time.sleep(.8); Z = '#simple .s-foot [data-s="zip"]'; ok("paso 2 con su botón", p.wait(f"document.querySelector('{Z}')&&!document.querySelector('{Z}').disabled", 30)); shot(p, "r_impresora_4"); t = time.time(); click(p, Z); f = got(p, ".zip", 150)
            if ok(f"baja el ZIP ({time.time() - t:.0f} s)", f, (toast(p), p.js("return document.querySelector('#simple').innerText.slice(0,400)"))):
                z = zipfile.ZipFile(f); sys.path.insert(0, os.path.join(ROOT, "docs/avion/tests")); from zip_piezas import piezas; L = piezas(z); ok(f"  {len(L)} piezas, {os.path.getsize(f) / 1e6:.1f} MB, ninguna vacía", len(L) > 15 and min(b for _, _, b in L) > 500, [i.filename for i in z.infolist()][:8]); T = " ".join(z.namelist()) + "".join(z.read(i).decode("utf8", "ignore") for i in z.infolist() if i.filename.endswith((".txt", ".json", ".csv"))); ok("  sin rastro del archivo", "SecretoXYZ" not in T and "import-guide" not in T, T[:200])
            time.sleep(1); shot(p, "r_impresora_5"); clean(p)
        finally: done(p)

    def foam():
        """PC, inglés, Avanzado y Simple, ya en foamboard: 3MF → parecido → planos en PDF y SVG"""
        p = page(1280, 800, ui="full", url=SERVER); downloads(p)
        try:
            p.js("window.plane.method('foamboard');return 1"); time.sleep(.8); p.wait(READY, 40); ok("3MF en pulgadas → avión", make(p, "caza_pulgadas.3mf")); n = p.js(NOW); ok("sigue en foamboard", n["m"] == "foamboard" and n["n"] == "My model", n)
            time.sleep(1); ok("la guía se ve encima de las placas", G(p)["visible"]); shot(p, "r_foam_1"); s = p.js("const q=await window.plane.foamPlans();return q&&{n:q.sheets.length,w:(q.warnings||[]).length}"); ok("salen los planos", s and s["n"] > 0, s)
            p.js("window.plane.plansView({open:true});return 1"); time.sleep(1); shot(p, "r_foam_2"); p.js("window.plane.plansView({open:false});return 1"); time.sleep(.5); ok("al cerrar los planos sigue la guía", G(p)["visible"])
            for k, e, head in (("pdf", ".pdf", b"%PDF"), ("svg", ".zip", b"PK")):
                p.js(f"window.plane.foamDownload('{k}');return 1"); f = got(p, e); ok(f"baja {k.upper()}: {os.path.getsize(f) / 1e6 if f else 0:.2f} MB", f and open(f, "rb").read(4).startswith(head), toast(p))
            p.js("window.plane.simple.ui('simple');return 1"); time.sleep(.8); ok("pasar a Simple conserva avión y guía", p.js(NOW)["n"] == "My model" and G(p)["visible"], (p.js(NOW), G(p))); p.js("window.plane.simple.stage(2);return 1"); time.sleep(1); shot(p, "r_foam_3")
            P = '#simple [data-s="pdf"]'; ok("en Simple también está el PDF", p.wait(f"document.querySelector('{P}')&&!document.querySelector('{P}').disabled", 60)); clean(p)
        finally: done(p)

    def foam_navegador():
        """lo que le pasa a un visitante: los planos de un avión que no es de la lista los calcula su navegador"""
        p = page(390, 844, url=BASE + "/workshop"); downloads(p)
        try:
            ok("STL → avión", make(p)); p.js("window.plane.simple.act('foamboard');return 1"); time.sleep(1); ok("foamboard desde el paso 1, con la guía", p.js(NOW)["m"] == "foamboard" and G(p)["visible"], (p.js(NOW), G(p))); p.js("window.plane.simple.stage(2);return 1"); P = '#simple [data-s="pdf"]'; p.wait(f"document.querySelector('{P}')&&!document.querySelector('{P}').disabled", 90); t = time.time(); click(p, P); f = got(p, ".pdf", 100)
            ok(f"PDF de {os.path.getsize(f) / 1e6 if f else 0:.2f} MB en {time.time() - t:.0f} s", f and open(f, "rb").read(4) == b"%PDF", toast(p)); print("   quién calculó:", p.js("return (window.planeEngine.log||[]).map(e=>e.path+' '+e.by+' '+(e.error||'')).slice(-6)")); clean(p)
        finally: done(p)

    def balsa():
        p = page(1280, 800, lang="es", url=SERVER)
        try:
            ok("avión", make(p)); s = p.js("return window.plane.balsa.support()"); print("   balsa para el caza:", s); ok("si no sale en balsa, dice por qué", s["ok"] or s["why"], s); shot(p, "r_balsa"); p.js("window.plane.undo();return 1"); time.sleep(.6); p.wait(READY, 40)
            p.js("window.plane.simple.act('balsa');return 1"); time.sleep(1); p.wait("window.plane.balsa.state().ready", 60); click(p, "#imp-chip [data-c=eye]"); time.sleep(.5); ok("en balsa la guía se puede ver encima de un avión de la lista", p.js("return window.plane.method()") == "balsa" and G(p)["visible"], (p.js(NOW), G(p))); shot(p, "r_balsa_2")
            p.js("window.planeImport.open();return 1"); ok("con balsa puesta: abrir, medir y usar otro", make(p, "biplano_metros.stl")); n = p.js(NOW); s = p.js("return window.plane.balsa.support()"); ok("queda en un material que sirve, o lo explica", n["m"] != "balsa" or s["ok"] or (s["why"] and len(p.js("return document.body.innerText")) > 200), (n, s)); print("   queda en:", n["m"], s, "·", toast(p)); shot(p, "r_balsa_3"); clean(p)
        finally: done(p)

    def compartir():
        p = page(1280, 800, url=SERVER); sent = []
        try:
            make(p); time.sleep(.8); d = json.loads(design(p)); L = p.js("return await window.plane.simple.link()"); ok(f"enlace corto ({len(L)} letras)", len(L) < 8000)
            q = Pg("about:blank", 390, 844, mobile=True, lang="es", ui=None); q.goto(SERVER.replace("?", "?ui=simple&") + L); q.wait(READY + "&&window.plane.simple&&document.querySelector('#f-model')", 60); time.sleep(1); e = json.loads(design(q)); ok("quien abre el enlace ve el avión", (e["name"], e["wing"], e["fuselage"]) == (d["name"], d["wing"], d["fuselage"]), q.js(NOW)); ok("  y ninguna guía", G(q) is None and not q.js("return !!document.querySelector('#imp-chip')")); ok("  ni se le crea memoria ni se le baja nada de esto", q.js("return (await indexedDB.databases()).map(x=>x.name).includes('mech3d-import')") is False and not q.js("return performance.getEntriesByType('resource').some(r=>/importui|importme|importfit/.test(r.name))")); clean(q, "(visita)"); kill(q)
            click(p, "#bar .mbtn"); click(p, "#sh-menu"); ok("publicar en Comunidad", p.wait("document.querySelector('#sh-pub input[name=plane]')", 20)); time.sleep(.5); p.js("const i=document.querySelector('#sh-pub input[name=plane]');i.value='Imported one';i.dispatchEvent(new Event('input',{bubbles:true}));const f=window.fetch;window.__sent=[];window.fetch=(u,o)=>{if(o&&o.body)window.__sent.push([String(u.url||u),typeof o.body==='string'?o.body:'(otra cosa)']);return f(u,o)};return 1"); shot(p, "r_compartir"); click(p, "#sh-pub .go"); time.sleep(2)
            sent = [b for u, b in p.js("return window.__sent") if "shared" in u]; ok(f"  se mandó sólo el diseño ({len(sent[0]) if sent else 0} letras)", len(sent) == 1 and len(sent[0]) < 20000 and set(json.loads(sent[0])["design"]) <= set(d) | {"build"}, sent and json.loads(sent[0]).keys()); W = urllib.request.urlopen(BASE + "/api/plane/shared?sort=new").read().decode(); ok("  y está publicado", "Imported one" in W, W[:300])
            p.js("document.querySelectorAll('dialog[open]').forEach(e=>e.close());return 1"); p.js("window.plane.simple.keep(window.plane.design(),1);return 1"); K = p.js("return JSON.stringify(localStorage)"); ok("«Mis aviones» guarda el diseño, no el modelo", len(K) < 60000 and "Int16" not in K, len(K)); ok("la guía sigue en su sitio", G(p)["visible"]); clean(p)
        finally: done(p)

    def cambiar():
        """cambiar de avión, volver al inicio, abrir uno guardado"""
        p = page(390, 844, url=SERVER)
        try:
            make(p); a = design(p); home = G(p)["home"]; p.js("window.plane.simple.act('gallery');return 1"); p.wait("document.querySelector('#gal[open]')", 10); time.sleep(.6); other = "glider" if home != "glider" else "trainer"; p.js(f"document.querySelector('.gal .gc[data-id={other}]').click();return 1"); time.sleep(.4); p.wait(f"document.querySelector('.gal .gc.on[data-id={other}]')", 10); time.sleep(.5)
            for k in range(4):                                       # (la galería vuelve a pintar el botón mientras carga: un clic justo ahí se pierde)
                click(p, ".gal .gfoot [data-g=use]"); q = p.wait("document.querySelector('.gal [data-g=yes]')", 3)
                if q: break
                shot(p, f"r_cambiar_sin_pregunta_{k}")
            ok(f"pregunta antes de cambiar el suyo (clic {k + 1})", q); q and k and print("   hizo falta más de un clic:", k + 1); click(p, ".gal [data-g=yes]"); time.sleep(1)
            p.wait(READY, 40); n = p.js(NOW); ok("otro de la lista: la guía se apaga y lo dice", n["t"] == other and not G(p)["visible"], (n, G(p))); chip_ = lambda: p.js("return document.querySelector('#imp-chip').innerText"); click(p, "#imp-chip [data-c=more]"); ok("  con su aviso", "changed planes" in chip_(), chip_()); shot(p, "r_cambiar"); click(p, "#imp-chip [data-c=more]")
            p.js("window.plane.undo();return 1"); time.sleep(.8); p.wait(READY, 40); ok("deshacer: vuelve el importado con su guía", design(p) == a and G(p)["visible"], (p.js(NOW), G(p))); time.sleep(1.2)
            p.ws.call("Page.navigate", url=BASE + "/"); p.wait("location.pathname==='/'&&document.querySelector('#go')&&typeof own!=='undefined'", 30); time.sleep(.6); T = p.js("return document.querySelector('#go').innerText+' | '+document.body.innerText.slice(0,500)"); shot(p, "r_cambiar_inicio"); p.ws.call("Page.navigate", url=SERVER); p.wait("location.pathname==='/workshop'&&window.plane&&window.plane.ready&&window.plane.ready()&&window.plane.simple&&window.planeImport&&window.planeImport.guide()", 60); time.sleep(1); ok("ir al inicio y volver: sigue igual, con la guía", design(p) == a and G(p)["visible"], (p.js(NOW), G(p)))
            p.ws.call("Page.navigate", url=SERVER.replace("?engine=server", "#new=canard")); time.sleep(1); p.wait("window.plane&&window.plane.ready&&window.plane.ready()&&window.plane.design().assist.type==='canard'", 60); p.wait("window.planeImport&&window.planeImport.guide()", 30); time.sleep(.8); K = ls(p, "mech3d.plane.saved") or {}; ok("empezar otro desde el inicio: el importado queda en «Mis aviones»", any(x["design"]["name"] == "My model" for x in K.values()), list(K)); ok("  y la guía, apagada", not G(p)["visible"], G(p))
            p.js("window.plane.set('wing.dihedral',7);return 1"); time.sleep(.8); p.js("localStorage.setItem('mech3d.plane.shared.now',JSON.stringify({id:'abc',name:'x',h:''}));return 1"); make(p, "biplano.obj"); K = ls(p, "mech3d.plane.saved"); ok("importar encima de uno cambiado: ése también se guarda, y el nuevo no queda como publicado", any(x["design"]["wing"]["dihedral"] == 7 for x in K.values()) and ls(p, "mech3d.plane.shared.now") is None, (list(K), ls(p, "mech3d.plane.shared.now"))); clean(p)
        finally: done(p)

    def modos():
        """Avanzado: inclinar, piezas separadas, trazar, doblar y servos de verdad, y navegador sin sitio para guardar"""
        p = page(1280, 800, ui="full", lang="es", url=SERVER)
        try:
            load(p, ["caza_mm.stl"]); R = S(p)["M"]["R"]; p.js("document.querySelector('.itilt').open=true;return 1"); p.js("const i=document.querySelector('[data-tilt=\"2\"]');i.value=8;i.dispatchEvent(new Event('input',{bubbles:true}));return 1"); time.sleep(.5); p.wait("!window.planeImport.state().measuring", 30); r = S(p)["M"]["R"]; ok("inclinar 8° lo gira 8°", abs(abs(r[0][0] * R[0][0] + r[0][1] * R[0][1] + r[0][2] * R[0][2]) - .99027) < .002, (R, r)); shot(p, "r_modos_1")
            p.js("const i=document.querySelector('[data-tilt=\"2\"]');i.value=0;i.dispatchEvent(new Event('input',{bubbles:true}));return 1"); time.sleep(.5); p.wait("!window.planeImport.state().measuring", 30); ok("y vuelve a su sitio", S(p)["M"]["ok"]); toB(p); ok("Avanzado enseña la tabla de medidas", p.js("return !!document.querySelector('.itab')")); use(p); vis = "window.planeImport.guide().visible"
            p.js("window.plane.explode(true);return 1"); ok("piezas separadas: se esconde", p.wait("!" + vis, 5)); p.js("window.plane.explode(false);return 1"); p.wait(vis, 5); p.js("window.plane.method('foamboard');return 1"); time.sleep(1.2); p.wait(READY, 40)
            for k, o, c in (("trazar", "await window.plane.trace.open()", "window.plane.trace.close()"), ("doblar", "await window.plane.fold.open()", "window.plane.fold.close()"), ("servos", "window.plane.radio.open('place')", "window.plane.radio.close()")):
                p.js(o + ";return 1"); time.sleep(1); ok(f"{k}: se esconden la guía y su ficha", p.wait(f"!{vis}&&!document.querySelector('#imp-chip').offsetParent", 15), (G(p), p.js("return document.body.className"))); shot(p, f"r_modos_{k}"); p.js(c + ";return 1"); time.sleep(.8); ok(f"  y al salir vuelven", p.wait(f"{vis}&&!!document.querySelector('#imp-chip').offsetParent", 10), (G(p), p.js("return document.body.className")))
            clean(p); chip(p, "remove"); time.sleep(.4); p.js("indexedDB.open=()=>{throw new Error('ventana privada')};return 1"); load(p, ["caza_mm.stl"]); click(p, "#imp [data-a=guide]"); p.wait("window.planeImport.guide()", 20); time.sleep(1); click(p, "#imp-chip [data-c=more]"); ok("sin sitio para guardar, lo dice", "Se perderá al recargar" in p.js("return document.querySelector('#imp-chip').innerText"), p.js("return document.querySelector('#imp-chip').innerText"))
        finally: done(p)

    def idiomas():
        """cambiar de idioma con cada pantalla abierta, y ningún texto del otro idioma"""
        p = page(1280, 800, lang="en", url=SERVER); ES = re.compile(r"[áéíóúñ¿¡]| de | el | la |avión|Medido", re.I); txt = lambda s: p.js(f"return [...document.querySelectorAll('{s}')].map(e=>e.innerText+' '+[...e.querySelectorAll('[title],[aria-label]')].map(x=>x.title+' '+(x.getAttribute('aria-label')||'')).join(' ')).join(' ')")
        def both(n, sel):
            a = txt(sel); ok(f"{n}: inglés entero", a and not ES.search(a), ES.findall(a or "")[:5]); p.js("window.i18n.set('es');return 1"); time.sleep(1); p.wait("!document.querySelector('#imp-busy')||document.querySelector('#imp-busy').hidden", 30); time.sleep(.5); b = txt(sel); W = re.findall(r"\b(?:the|your|with|from|wing|match|this)\b", b, re.I); ok("  y en español", b and b != a and (ES.search(b) or "Importar" in b) and not W, W[:6]); p.js("window.i18n.set('en');return 1"); time.sleep(1); p.wait("!document.querySelector('#imp-busy')||document.querySelector('#imp-busy').hidden", 30); time.sleep(.4)
        try:
            both("menú y galería", "#f-model,#gal-model"); p.js("window.planeImport.open();return 1"); p.wait("document.querySelector('#imp-file')", 20); both("elegir", "#imp"); files(p, ["pieza.step"]); p.wait("document.querySelector('#imp .ie')", 20); both("error", "#imp"); load(p, ["biplano_metros.stl"]); both("colocación", "#imp"); s = S(p)["span"]; ok("cambiar de idioma no pierde el modelo", S(p)["scr"] == "A" and s == S(p)["span"]); toB(p); both("comparación", "#imp"); p.wait(B_READY, 40); use(p); click(p, "#imp-chip [data-c=more]"); both("ficha", "#imp-chip"); clean(p)
        finally: done(p)

    def roto():
        """sin red al pedir la ventana, archivo que cambia de tipo, dos seguidos, y aviones guardados estropeados"""
        p = page(390, 844, url=SERVER)
        try:
            p.ws.call("Network.emulateNetworkConditions", offline=True, latency=0, downloadThroughput=-1, uploadThroughput=-1); p.js("window.planeImport.open();return 1"); ok("sin red lo dice, no se queda mudo", p.wait("/couldn't load/.test(document.querySelector('#toasts').innerText)", 15), toast(p)); p.ws.call("Network.emulateNetworkConditions", offline=False, latency=0, downloadThroughput=-1, uploadThroughput=-1); p.js("window.planeImport.open();return 1"); ok("con red, a la segunda abre", p.wait("window.planeImport.state().scr==='pick'", 20), S(p)); p.pump(); p.errors.clear(); p.failed.clear()
            files(p, ["biplano.obj"]); time.sleep(.05); p.js("return 1"); files(p, ["caza_mm.stl"], "#file-in"); ok("dos archivos seguidos: gana el último", p.wait("window.planeImport.state().scr==='A'", 40)); time.sleep(1.5); ok("  y es el caza", S(p)["M"]["layout"] == "conventional", S(p)["M"].get("layout")); p.js("document.querySelector('#imp').close();window.planeImport.open();return 1"); time.sleep(.6); files(p, ["caza_mm.stl"]); ok("cerrar y abrir enseguida: funciona", p.wait("window.planeImport.state().scr==='A'", 30), S(p)); key(p, "Escape", 27)
            p.js("await new Promise(ok=>{const r=indexedDB.open('mech3d-import',1);r.onupgradeneeded=()=>r.result.createObjectStore('guide');r.onsuccess=()=>{const x=r.result.transaction('guide','readwrite');x.objectStore('guide').put({v:1,q:new Int16Array(9),s:1,c0:[0,0,0],pose:{R:'<img src=x onerror=MAL=1>'},span:1e9},'g');x.oncomplete=()=>{r.result.close();ok()}}});return 1"); again(p); ok("una guía guardada estropeada no rompe el taller", p.js("return !window.MAL&&!window.planeImport.guide()&&window.plane.ready()")); ok("  y se puede abrir otro", load(p, ["caza_mm.stl"])); clean(p)
        finally: done(p)

    def piezas():
        """quien imprime: el avión en 23 STL. Todos en su sitio, sólo unos cuantos y los que faltan después, cada uno en su cama, y una pieza suelta"""
        I = sorted(glob.glob(f"{M}/piezas/sitio_*.stl")); p = page(390, 844, lang="es", url=SERVER); say = lambda: p.js("return document.querySelector('#imp').innerText"); again_ = lambda: p.wait("window.planeImport.state().scr==='wait'", 5) and p.wait("window.planeImport.state().scr==='A'", 60)
        p.ws.call("Emulation.setUserAgentOverride", userAgent="Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 Chrome/140 Mobile Safari/537.36")
        try:
            p.js("window.planeImport.open();return 1"); p.wait("document.querySelector('#imp-file')", 20); ok("dice que se pueden elegir todas juntas", "varios archivos" in say()); ok(f"un teléfono abre las {len(I)} a la vez", load(p, I) and S(p)["M"]["ok"] and S(p)["span"] == 1000, say()); ok("  y no dice que las alas son una lámina", "lámina" not in say(), say())
            load(p, I[:10]); ok("sólo unas cuantas: lo dice arriba y ofrece añadir", not S(p)["M"]["ok"] and "piezas que falten" in say() and seen(p, "#imp [data-a=add]")); shot(p, "r_piezas_1"); p.js("document.querySelector('.ibody').scrollTop=0;return 1"); click(p, "#imp [data-a=add]"); files(p, I[8:], "#imp-more"); again_(); ok("  al añadir las otras sale entero (las repetidas no se duplican)", S(p)["M"]["ok"] and S(p)["span"] == 1000, (S(p)["span"], S(p)["M"].get("why"))); shot(p, "r_piezas_2")
            for n, f in (("cada una en su cama", sorted(glob.glob(f"{M}/piezas/cama_*.stl"))), ("todas en una bandeja", ["piezas/placa.stl"])): load(p, f); ok(f"{n}: explica que están sueltas y manda a otro archivo", not S(p)["M"]["ok"] and "sueltas" in say() and p.js("return document.querySelector('#imp [data-a=other].go')&&!document.querySelector('#imp [data-a=guide].go')&&document.querySelector('#imp [data-a=like]').getAttribute('aria-disabled')") == "true", say()); shot(p, "r_piezas_" + f[0].split("/")[-1][:4])
            click(p, "#imp #imp-top [data-a=other]"); files(p, ["caza_mm.stl"], "#imp-more"); again_(); ok("otro archivo desde ahí mismo: sustituye, no se suma", S(p)["M"]["ok"] and S(p)["span"] == 1050, S(p)["span"]); load(p, ["piezas/suelta.stl"]); ok("una pieza suelta sirve de guía", not S(p)["M"]["ok"] and p.js("return !!document.querySelector('#imp [data-a=guide].go')")); load(p, [I[0]] * 1 + I[1:] + sorted(glob.glob(f"{M}/piezas/cama_*.stl")) * 4); ok("más de 100 a la vez: lo dice", "demasiados archivos" in say(), say()); clean(p)
        finally: done(p)

    def pesos():
        """qué baja una visita normal y qué baja al usarlo (comprimido, medido por Chrome)"""
        p = page(url=BASE + "/workshop")
        try:
            Q = "return performance.getEntriesByType('resource').filter(r=>/\\/(plane\\/|a\\/\\w+\\.)import/.test(r.name)).map(r=>[r.name.split('/').pop().split('?')[0].replace(/^[0-9a-f]{12}\\./,''),r.encodedBodySize])"; time.sleep(1.5); a = p.js("const s={};"+Q.replace("return ","return Object.entries(Object.fromEntries((",1)+")))"); ok(f"visita normal: sólo las entradas {a}", [x[0] for x in a] == ["importstart.js"] and a[0][1] < 4000, a); p.js("performance.clearResourceTimings();window.planeImport.open();return 1"); p.wait("document.querySelector('#imp-file')", 20); time.sleep(2.5); b = p.js("return performance.getEntriesByType('resource').map(r=>[r.name.split('/').pop().split('?')[0],r.encodedBodySize])"); print("   al abrir la ventana:", b, f"= {sum(x[1] for x in b) / 1000:.0f} KB")
            p.js("performance.clearResourceTimings();return 1"); files(p, ["caza_mm.stl"]); p.wait("window.planeImport.state().scr==='A'", 40); toB(p); c = p.js("return performance.getEntriesByType('resource').map(r=>[r.name.split('/').pop().split('?')[0],r.encodedBodySize])"); ok(f"con el archivo abierto sólo se pide el Worker {c}", all(x[0] in ("importmesh_worker.js", "importmeasure.js") for x in c), c)
            u = next(iter(p.js("return performance.getEntriesByType('resource').map(r=>r.name).filter(n=>/importmesh_worker/.test(n))")), None) or p.js(f"return new URL('importmesh_worker.js?v=1',document.querySelector('script[src*=importstart]').src).href"); h = urllib.request.urlopen(u).headers.get("Content-Security-Policy"); ok("el Worker, sin red", h == "default-src 'none'; script-src 'self'", h); clean(p)
        finally: done(p)

    def textos():
        """ni un texto en español sin traducir en lo nuevo, y nada de este PC en lo que se publica"""
        r = subprocess.run([PROJECT + "/.venv/bin/python", "docs/avion/tests/test_i18n.py", "texts", "parity"], cwd=ROOT, capture_output=True, text=True); L = re.findall(r"^\w+\.\w+:\d+\|.*", r.stdout, re.M); ok("test_i18n: nada nuevo sin traducir en estos archivos", "sin traducir de" in r.stdout and not [q for q in L if q.startswith("import")], r.stdout[-400:] + r.stderr[-300:]); print("   de otros:", [q[:70] for q in L]); D = ROOT + "/app/static/plane/"
        for f in ("importstart.js", "importui.js", "importfit.js", "importmesh.js", "importmesh_worker.js", "importmeasure.js", "import.css"): t = open(D + f, encoding="utf8").read(); e = re.findall("[\U0001F300-\U0001FAFF]", t); ok(f"{f}: sin rutas, correos ni emojis", not re.search(r"/home/|/Users/|@\w+\.\w+|localhost|127\.0\.0\.1|https?://(?!www\.w3\.org|schemas\.)", t) and not e, e or re.findall(r"/home/\S+|https?://\S+", t)[:3])
        rd = lambda f: open(D + f, encoding="utf8").read(); ui = rd("importui.js"); N = [set(re.findall(r"(\w+): ", x)) for x in re.findall(r"\n    N: \{(.*?)\},", ui)]; E = [set(re.findall(r"(\w+): ", x)) for x in re.findall(r"\n    err: \{(.*?)\},", ui)]; notes = set(re.findall(r"(?:notes|warn|note)\.push\('(\w+)'\)", rd("importfit.js") + rd("importmeasure.js") + rd("importmesh_worker.js"))) - {"engine", "thin"}; codes = set(re.findall(r"'(\w+)'", re.search(r"CODES = \[(.*?)\]", rd("importmesh.js")).group(1))) - {"empty", "cancel"}
        ok(f"cada aviso ({len(notes)}) y cada error ({len(codes)}) tiene su frase en los dos idiomas", len(N) == len(E) == 2 and len(notes) > 8 and all(notes <= x for x in N) and all(codes <= x for x in E), (notes - N[0], codes - E[0]) if N and E else ui[:0])
        n = subprocess.run(["node", HERE + "/e2/versiones.mjs", D], capture_output=True, text=True); ok("los «?v=» son los del taller", n.returncode == 0 and "iguales" in n.stdout, n.stdout + n.stderr)
    return locals()


def server(root, port, tmp):
    env = {**{k: v for k, v in os.environ.items() if not k.startswith("MECH3D_")}, "PYTHONDONTWRITEBYTECODE": "1", "HOST": "127.0.0.1", "PORT": str(port), "MECH3D_WORK": tmp + "/w", "MECH3D_DATA": tmp + "/d", "MECH3D_STATS_KEY": "prueba-local-prueba-local-prueba", "MECH3D_TRUST_PROXY": "1", "MECH3D_QUICK": "4", "MECH3D_CAD_PROCS": "4", "MECH3D_READY": os.path.join(PROJECT, "deploy/ready")}
    return subprocess.Popen(["nice", "-n", "10", PROJECT + "/.venv/bin/python", "-m", "app.public"], cwd=root, env=env, stdout=open(tmp + "/log", "w"), stderr=subprocess.STDOUT)


PROJECT = os.path.normpath(os.path.join(HERE, "../../../.."))
if __name__ == "__main__":
    if sys.argv[1:2] == ["--dentro"]:
        parts()[sys.argv[2]](); from base import end; end()
    A = sys.argv[1:]; opt = {"--raiz": os.path.join(HERE, "../../../.."), "--puerto": "8240", "--a-la-vez": "6", "--capturas": ""}; gpu = "--sin-gpu" not in A; A = [a for a in A if a != "--sin-gpu"]
    for k in opt:
        if k in A: i = A.index(k); opt[k] = A[i + 1]; del A[i:i + 2]
    if "-h" in A or "--help" in A or any(a.split(":")[0] not in OWN + UI + ELSE + ["tallas"] for a in A): sys.exit(__doc__)
    root, tmp = os.path.abspath(opt["--raiz"]), tempfile.mkdtemp(prefix="imp-"); shots = os.path.abspath(opt["--capturas"]) if opt["--capturas"] else tmp + "/capturas"; os.makedirs(shots, exist_ok=True); url = f"http://127.0.0.1:{opt['--puerto']}/workshop"; bad, t0 = [], time.time(); srv = None
    try:
        subprocess.run(["node", HERE + "/muestras.mjs", tmp + "/muestras"], check=True); subprocess.run(["node", HERE + "/e3/piezas.mjs", tmp + "/muestras/piezas", "trainer"], check=True, stdout=subprocess.DEVNULL); srv = server(root, opt["--puerto"], tmp)
        for _ in range(200):
            if srv.poll() is not None: sys.exit("el servidor no arranca:\n" + open(tmp + "/log").read()[-1500:])
            try: urllib.request.urlopen(url, timeout=2); break
            except Exception: time.sleep(.2)
        env = {**os.environ, "IMP_URL": url, "IMP_MUESTRAS": tmp + "/muestras", "IMP_RAIZ": root, **({"IMP_GPU": "1"} if gpu else {})}

        def one(p):
            d = f"{shots}/{p.replace(':', '_')}"; os.makedirs(d, exist_ok=True); cmd = [sys.executable, "-u", os.path.abspath(__file__), "--dentro", p] if p in OWN else [sys.executable, "-u", HERE + "/e3/otros.py", p] if p in ELSE else [sys.executable, "-u", HERE + "/e3/test_ui.py", p]; t = time.time()
            r = subprocess.run([PROJECT + "/docs/avion/tests/heavy.sh", "timeout", "240", *cmd], env={**env, "IMP_CAPTURAS": d}, cwd=HERE + "/e3", capture_output=True, text=True); return p, r.returncode, r.stdout, r.stderr, time.time() - t
        with cf.ThreadPoolExecutor(int(opt["--a-la-vez"])) as X:
            for p, code, out, err, t in X.map(one, A or OWN + UI + TALLAS + ELSE):
                lines = [q for q in out.splitlines() if not q.startswith("  bien ")]; print(f"\n== {p} ({t:.0f} s){'' if code == 0 else '  <<< FALLA'}", *lines, *(err.strip().splitlines()[-6:] if code else []), sep="\n", flush=True); bad += [p] * bool(code)
        log = open(tmp + "/log").read(); e = re.findall(r"Traceback.*|.*Exception.*", log)
        if e: bad.append("servidor"); print("\n== servidor", log[-1500:])
    finally:
        if srv: srv.terminate(); srv.wait(20)
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"\n{'TODO BIEN' if not bad else 'FALLA: ' + ', '.join(bad)} · {time.time() - t0:.0f} s"); sys.exit(bool(bad))
