"""La ventana y la guía en Chrome de verdad (sin ventana). Cada parte abre su Chrome y va aparte:
    IMP_MUESTRAS=<carpeta de muestras.mjs> python3 test_ui.py entradas|flujo|guia|privado|fugas|teclado|malos|primera|tallas:<ancho>x<alto>:<es|en>:<simple|full>"""
from base import *
import base as B
what = sys.argv[1]
READY = "window.plane.ready()"


def full_design(p): return p.js("return JSON.stringify(window.plane.design())")
def toB(p):
    click(p, "#imp [data-a=like]"); return p.wait("(()=>{const s=window.planeImport.state();return s.scr==='B'&&(s.res&&s.res.like||s.bad)&&document.querySelector('#imp-b')&&document.querySelector('#imp-b').children.length})()", 60)
def use(p): click(p, "#imp [data-a=use]"); p.wait("window.planeImport.guide()&&!window.planeImport.state().open", 20); time.sleep(.5); p.wait(READY, 40); ver_guia(p)
def clean(p, n=""): ok("consola limpia " + n, not p.errors and not p.failed, (p.errors, p.failed))
def drag(p, paths, x=400, y=400):
    d = {"items": [], "files": paths, "dragOperationsMask": 1}
    for t in ("dragEnter", "dragOver"): p.ws.call("Input.dispatchDragEvent", type=t, x=x, y=y, data=d)
    time.sleep(.3); h = p.js("return !!document.querySelector('#imp-drop')"); p.ws.call("Input.dispatchDragEvent", type="drop", x=x, y=y, data=d); time.sleep(.3); return h


def entradas():
    p = page()
    try:
        click(p, "#bar .mbtn"); ok("botón en el menú, visible y con su texto", seen(p, "#f-model") and p.js("return document.querySelector('#f-model').innerText.trim().replace('…','')") == "Import a 3D model"); click(p, "#f-model")
        ok("abre la ventana y cierra el menú", p.wait("window.planeImport.state().scr==='pick'", 20) and not p.js("return !!document.querySelector('.menu.open')")); key(p, "Escape", 27); ok("Escape cierra", not S(p)["open"])
        p.js("window.plane.gallery.open({});return 1"); time.sleep(.6); ok("fila en la galería", seen(p, "#gal-model")); shot(p, "galeria_1280"); click(p, "#gal-model"); ok("encima de la galería", p.wait("window.planeImport.state().scr==='pick'", 20)); key(p, "Escape", 27); ok("al cerrar sigue la galería", p.js("return !!document.querySelector('#gal[open]')")); p.js("window.plane.gallery.close();return 1")
        ok("al soltar un STL avisa y abre", drag(p, [f"{M}/caza_mm.stl"]) and p.wait("window.planeImport.state().scr==='A'", 40), S(p)); ok("el aviso se va", p.js("return !document.querySelector('#imp-drop')")); key(p, "Escape", 27)
        j = os.path.join(SH, "avion_prueba.json"); d = json.loads(full_design(p)); d["name"] = "Suelto"; open(j, "w").write(json.dumps(d)); drag(p, [j]); ok("soltar un .json abre ese diseño", p.wait("window.plane.design().name==='Suelto'", 15), p.js("return window.plane.design().name")); ok("sin ventana", not S(p)["open"])
        files(p, ["caza_mm.stl"], "#file-in"); ok("«Abrir un archivo» con un STL va a la ventana", p.wait("window.planeImport.state().scr==='A'", 40)); ok("sin aviso de error del taller", not p.js("return document.querySelector('#toasts .err')")); key(p, "Escape", 27)
        files(p, [j], "#file-in"); time.sleep(.5); ok("«Abrir un archivo» con .json como siempre", not S(p)["open"] and "Suelto" in p.js("return document.querySelector('#status').textContent+window.plane.design().name"))
        drag(p, [f"{M}/pieza.step"]); ok("STEP: dice cómo exportarlo", p.wait("document.querySelector('#imp .ie')", 20) and "Export → STL" in p.js("return document.querySelector('#imp .ie').innerText")); ok("está en la página una sola vez", p.js("return document.querySelectorAll('script[src*=importstart]').length") == 1); clean(p)
    finally: kill(p)


def flujo():
    p = page(ui="full")
    try:
        ok("STL en pulgadas y girado se lee", load(p, ["biplano_metros.stl"])); s = S(p); ok("reconoce el biplano y su tamaño", s["M"]["ok"] and s["M"]["layout"] == "biplane" and 900 < s["span"] < 1300, (s["span"], s["M"].get("layout"))); before = full_design(p)
        p.js("const r=document.querySelector('#imp-span');r.value=1200;r.dispatchEvent(new Event('input',{bubbles:true}));return 1"); ok("cambia el tamaño", S(p)["span"] == 1200)
        ok("pantalla Comparación", toB(p)); s = S(p); ok("parecido alto", s["res"] and s["res"]["like"][0] > .9, s["res"]); ok("nada cambió en el taller", full_design(p) == before); ok("dice que no es idéntico y que es una beta", "not identical" in p.js("return document.querySelector('#imp').innerText") and "Beta" in p.js("return document.querySelector('#imp').innerText"))
        t = s["res"]["type"]; p.js("document.querySelector('[data-q=gear]').open=true;return 1"); click(p, "[data-k=gear][data-v=taildragger]"); ok("elige ruedas y se rehace", p.wait("document.querySelector('[data-k=gear][data-v=taildragger][aria-pressed=true]')&&document.querySelector('#imp-busy').hidden", 40)); ok("el foco sigue en la opción", p.js("return document.activeElement.dataset.v") == "taildragger")
        p.js("document.querySelector('[data-q=wings]').open=true;return 1"); click(p, "[data-k=wings][data-v='1']"); p.wait("document.querySelector('#imp-busy').hidden", 40); time.sleep(.3); low = S(p); ok("un ala: el parecido lo nota", low["res"]["like"][2] < s["res"]["like"][2], low["res"]); click(p, "[data-k=wings][data-v='2']"); p.wait("document.querySelector('#imp-busy').hidden", 40); time.sleep(.3)
        for v in ("model", "plane", "both"): click(p, f"[data-a=what][data-v={v}]")
        click(p, "[data-a=look][data-v=side]"); shot(p, "B_lado_1280"); use(p); d = json.loads(full_design(p)); g = G(p)
        ok("el avión nuevo está puesto", d["name"] == "My model" and d["wing"]["span"] == 1200 and d["gear"]["kind"] == "taildragger", (d["name"], d["wing"]["span"], d.get("gear"))); ok("la guía queda al 25 %", g and g["visible"] and g["op"] == .25 and g["span"] == 1200, g); ok("cama de la persona", d["print"]["bed"] == json.loads(before)["print"]["bed"])
        ok("la guía cae sobre el avión", p.js("""const v=window.plane._view,g=v.scene.getObjectByName('import-guide'),q=window.planeImport._,b=v.boxOfVisible();const a=g.children[0].geometry.attributes.position,t=b.min.clone();let lo=[1e9,1e9,1e9],hi=[-1e9,-1e9,-1e9];for(let i=0;i<a.count;i++){t.set(a.getX(i),a.getY(i),a.getZ(i)).applyMatrix4(g.matrixWorld);['x','y','z'].forEach((k,j)=>{lo[j]=Math.min(lo[j],t[k]);hi[j]=Math.max(hi[j],t[k])})}
          return Math.abs(lo[1]+600)<3&&Math.abs(hi[1]-600)<3&&Math.abs(lo[0]-Math.max(lo[0],b.min.x))<90"""))
        p.js("window.plane.undo();return 1"); time.sleep(.5); p.wait(READY, 40); ok("un solo deshacer devuelve el de antes", full_design(p) == before, "distinto"); g = G(p); ok("la guía no se mueve, pero se apaga: es de otro avión", not g["visible"] and g["span"] == 1200, g); ok("y lo dice", "you changed planes" in p.js("return document.querySelector('#imp-chip').innerText"))
        p.js("window.plane.redo();return 1"); time.sleep(.5); p.wait(READY, 40); ok("rehacer la vuelve a encender", G(p)["visible"] and json.loads(full_design(p))["name"] == "My model"); clean(p)
    finally: kill(p)


def guia():
    p = page()
    try:
        load(p, ["caza_mm.stl"]); ok("tamaño del archivo en mm", S(p)["span"] == 1050, S(p)["span"]); d0 = full_design(p); click(p, "#imp [data-a=guide]"); ok("guía puesta", p.wait("window.planeImport.guide()&&window.planeImport.guide().visible&&window.planeImport.guide().lines", 30), G(p)); ok("el diseño ni se entera", full_design(p) == d0)
        ok("ficha a la vista", seen(p, "#imp-chip [data-c=eye]") and seen(p, "#imp-chip .op")); click(p, "#imp-chip [data-c=eye]"); ok("se oculta", not G(p)["visible"]); click(p, "#imp-chip [data-c=eye]"); ok("y se muestra", G(p)["visible"])
        p.js("const r=document.querySelector('#imp-chip .op');r.value=70;r.dispatchEvent(new Event('input',{bubbles:true}));return 1"); ok("transparencia", G(p)["op"] == .7); click(p, "#imp-chip [data-c=more]"); g = G(p); click(p, "#imp-chip [data-c=mv][data-v='1']"); click(p, "#imp-chip [data-c=mv][data-v='2']"); q = G(p); ok("se mueve atrás y arriba", q["dx"] > g["dx"] and q["dz"] > g["dz"], (g, q))
        click(p, "#imp-chip [data-c=fit]"); ok("Igualar: la envergadura del avión, morro con morro", G(p)["span"] == 1000 and G(p)["dx"] == 0, G(p)); p.js("window.plane.set('wing.span',1300);return 1"); time.sleep(.4); ok("cambiar el avión no cambia la guía", G(p)["span"] == 1000 and G(p)["visible"], G(p))
        n = p.js("const v=window.plane._view,b=v.boxOfVisible();return [b.min.y,b.max.y]"); ok("no cuenta para encuadrar", abs(n[1] - 650) < 5, n)
        p.js("window.plane.explode(true);return 1"); ok("con las piezas separadas se esconde", p.wait("!window.planeImport.guide().visible", 5)); ok("y lo dice", "Hidden in this view" in p.js("return document.querySelector('#imp-chip').innerText")); p.js("window.plane.explode(false);return 1"); ok("y vuelve", p.wait("window.planeImport.guide().visible", 5))
        p.js("window.plane.viewMode('bed');return 1"); time.sleep(.4); q = p.js("return [window.plane._view.printMode,window.planeImport.guide().visible]"); ok("en la cama se esconde", not q[0] or not q[1], q); p.js("window.plane.viewMode('solid');return 1"); time.sleep(.3)
        for k, on, off in (("trace", "trace-on", "window.plane.trace.close()"),): p.js(f"document.body.classList.add('{on}');return 1"); ok(f"al {k} se esconde", p.wait("!window.planeImport.guide().visible", 3)); p.js(f"document.body.classList.remove('{on}');return 1"); p.wait("window.planeImport.guide().visible", 3)
        p.js("window.plane.parts.close&&0;const d=window.plane.design();window.plane.method('foamboard');return 1"); p.wait(READY, 40); time.sleep(.8); ok("en foamboard sigue", G(p)["visible"]); shot(p, "guia_foam_1280"); p.js("window.plane.method('print3d');return 1"); p.wait(READY, 40)
        p.js("window.plane.gallery.close();window.plane.chooseType('biplane',1000);return 1"); time.sleep(.5); p.wait(READY, 40); g = G(p); ok("otro avión: se apaga y lo dice", not g["visible"] and "changed planes" in p.js("return document.querySelector('#imp-chip').innerText"), g); click(p, "#imp-chip [data-c=eye]"); ok("con el ojo se enciende ahí", G(p)["visible"] and G(p)["home"] == "biplane", G(p))
        time.sleep(1); g = G(p); ok("guardada", g["saved"] is True, g); p.ws.call("Page.reload"); time.sleep(1.5); p.wait("window.plane&&window.plane.simple&&window.planeImport&&window.planeImport.guide()", 90); q = G(p); ok("al recargar vuelve igual", q and all(q[k] == g[k] for k in ("span", "op", "dx", "dz", "tris", "home", "on")) and p.wait("window.planeImport.guide().visible", 30), (g, q))
        p.wait("document.querySelector('#imp-chip')"); click(p, "#imp-chip [data-c=more]"); click(p, "#imp-chip [data-c=place]"); ok("«Girar o cambiar tamaño» la abre otra vez", p.wait("window.planeImport.state().scr==='A'", 40) and S(p)["span"] == g["span"], S(p)["span"]); ok("con su medida", bool(S(p)["M"] and S(p)["M"]["ok"])); key(p, "Escape", 27)
        click(p, "#imp-chip [data-c=more]"); click(p, "#imp-chip [data-c=like]"); ok("«Hacer uno parecido» desde la guía guardada", p.wait("window.planeImport.state().res&&window.planeImport.state().res.like", 60) and S(p)["res"]["like"][0] > .9, S(p)["res"]); key(p, "Escape", 27)
        click(p, "#imp-chip [data-c=more]"); click(p, "#imp-chip [data-c=remove]"); ok("quitar la guía", G(p) is None and not p.js("return document.querySelector('#imp-chip')||window.plane._view.scene.getObjectByName('import-guide')")); time.sleep(.5)
        ok("y se borra de la memoria", p.js("return await new Promise(ok=>{const r=indexedDB.open('mech3d-import',1);r.onsuccess=()=>{const q=r.result.transaction('guide').objectStore('guide').count();q.onsuccess=()=>{r.result.close();ok(q.result)}}})") == 0); clean(p)
    finally: kill(p)


def privado():
    p = page()
    try:
        import shutil; f = os.path.join(SH, "NombreSecretoXYZ.stl"); shutil.copy(f"{M}/caza_mm.stl", f);         link = lambda: p.js("return await window.plane.simple.link()"); load(p, [f]); toB(p); use(p); p.js("window.__blob=null;const c=URL.createObjectURL;URL.createObjectURL=(b)=>{window.__blob=b;return c.call(URL,b)};return 1"); L = link()
        p.js("document.querySelector('#f-download').click();return 1"); time.sleep(.5); J = p.js("return window.__blob?await window.__blob.text():''"); ok("el .json es sólo el diseño", 2000 < len(J) < 40000 and set(json.loads(J)) <= set(json.loads(full_design(p))), len(J)); G0 = G(p)
        p.js("document.querySelector('#imp-chip [data-c=more]').click();document.querySelector('#imp-chip [data-c=remove]').click();return 1"); ok("el enlace es idéntico con y sin guía", link() == L, (len(L),)); ok(f"y corto: {len(L)} letras (la guía tiene {G0['tris']} triángulos)", len(L) < 8000)
        ls = p.js("return JSON.stringify(localStorage)"); ok("el nombre del archivo no queda en ninguna parte", not any("NombreSecreto" in x for x in (ls, J, full_design(p), p.js("return document.documentElement.outerHTML")))); 
        q = page(); q.js("window.planeImport.open();return 1"); q.wait("document.querySelector('#imp-file')"); time.sleep(2); q.js("performance.clearResourceTimings();return 1"); files(q, [f]); q.wait("window.planeImport.state().scr==='A'", 40); toB(q); n = q.js("return performance.getEntriesByType('resource').map(r=>r.name)"); kill(q); ok("primera vez, con el archivo abierto: sólo se pide el Worker", len(n) <= 2 and all("/plane/import" in x for x in n), n); clean(p)
    finally: kill(p)


COUNT = """window.__gl=[];window.__wk=[];const g=HTMLCanvasElement.prototype.getContext;HTMLCanvasElement.prototype.getContext=function(t,...a){const c=g.call(this,t,...a);if(c&&/webgl/.test(t)&&!window.__gl.some(x=>x.deref()===c))window.__gl.push(new WeakRef(c));return c};
const W=Worker;window.Worker=class extends W{constructor(...a){super(...a);this.__on=true;window.__wk.push(this)}terminate(){this.__on=false;super.terminate()}};return 1"""


def fugas():
    p = page()
    try:
        p.js(COUNT); alive = "return [window.__gl.filter(x=>{const c=x.deref();return c&&!c.isContextLost()}).length,window.__wk.filter(w=>w.__on).length,document.querySelectorAll('canvas').length]"; a = p.js(alive); ts = []
        for i in range(10):
            t = time.time(); load(p, ["caza_mm.stl"]); b = p.js(alive)
            if i % 2: toB(p)
            key(p, "Escape", 27); time.sleep(.15); ts.append(round(time.time() - t, 1))
        c = p.js(alive); ok("abierta: un contexto y un Worker", b[0] == a[0] + 1 and b[1] == a[1] + 1, (a, b)); ok("cerrar 10 veces no deja contextos, Workers ni lienzos", c == a, (a, c)); ok("la vista del taller sigue viva", p.js("return !window.plane._view.renderer.getContext().isContextLost()")); print("   s por vuelta", ts); clean(p)
    finally: kill(p)


def teclado():
    p = page()
    try:
        p.js("document.querySelector('#bar .mbtn').focus();return 1"); key(p, "Enter", 13, text="\r"); p.js("document.querySelector('#f-model').focus();return 1"); key(p, "Enter", 13, text="\r"); ok("se abre con el teclado y el foco va al botón", p.wait("window.planeImport.state().scr==='pick'&&document.activeElement.dataset.a==='pick'", 20)); files(p, ["caza_mm.stl"]); p.wait("window.planeImport.state().scr==='A'", 40)
        ok("al cambiar de pantalla el foco va al título", p.js("return document.activeElement.id") == "imp-t"); seen_ = []
        for _ in range(16): key(p, "Tab", 9); seen_.append(p.js("const a=document.activeElement;return a===document.body?'':(a.closest('#imp')?'':'FUERA ')+(a.id||a.dataset.v||a.dataset.a||a.tagName)"))
        ok("Tab pasa por todo y no sale de la ventana", not any("FUERA" in x for x in seen_) and {"turn", "flip", "up", "tip", "imp-span", "imp-rng", "guide", "like", "close", "imp-3d"} <= set(seen_), seen_)
        d = full_design(p); p.js("window.plane.set('wing.span',1040);document.querySelector('#imp-3d').focus();return 1"); e = full_design(p); key(p, "z", 90, 2); key(p, "3", 51, 0, "3"); ok("Ctrl+Z dentro de la ventana no deshace detrás", full_design(p) == e and e != d); a = p.js("return document.querySelector('#imp-nose').style.transform"); key(p, "ArrowLeft", 37); time.sleep(.3); ok("las flechas giran la vista", p.js("return document.querySelector('#imp-nose').style.transform") != a)
        p.js("document.querySelector('[data-v=flip]').focus();return 1"); key(p, "Enter", 13, text="\r"); ok("girar con el teclado mide otra vez", p.wait("!window.planeImport.state().measuring", 30) and p.js("return document.activeElement.dataset.v") == "flip"); r = p.js("""const w=[...document.querySelectorAll('#imp button,#imp input,#imp [role]')].filter(e=>e.offsetParent&&!(e.getAttribute('aria-label')||e.innerText||e.getAttribute('aria-labelledby')||(e.labels&&e.labels.length)||e.getAttribute('role')==='status'));return w.map(e=>e.outerHTML.slice(0,90))"""); ok("todo tiene nombre para el lector", not r, r)
        ax = p.ws.call("Accessibility.getFullAXTree")["result"]["nodes"]; dl = [n for n in ax if n.get("role", {}).get("value") == "dialog"]; ok("ventana con nombre", dl and dl[0]["name"]["value"] == "Placement", [n.get("name") for n in dl]); toB(p); ok("los parecidos se leen", "Match: top" in p.js("return document.querySelector('.isim').getAttribute('aria-label')")); key(p, "Escape", 27); ok("Escape cierra y el foco vuelve", not S(p)["open"] and p.js("return document.activeElement!==null")); clean(p)
    finally: kill(p)


def malos():
    p = page(390, 844)
    try:
        for f, w in (("malo_vacio.stl", ""), ("malo_no_es_zip.3mf", ""), ("malo_es_png.stl", ""), ("malo_bomba.3mf", ""), ("malo_bucle.3mf", ""), ("malo_plano.stl", ""), ("pieza.step", "Export → STL")):
            t = time.time(); load(p, [f]); r = p.js("const e=document.querySelector('#imp .ie');return e&&e.innerText"); s = S(p); ok(f"{f}: lo dice y deja seguir ({time.time() - t:.1f} s): {r}", (((r and w in r) or f == "malo_plano.stl") and (seen(p, "#imp [data-a=pick]") or seen(p, "#imp [data-a=guide]"))), (r, s["scr"]))
        shot(p, "error_390"); load(p, ["malo_cortado.stl"]); print("   cortado:", S(p)["scr"], p.js("return (document.querySelector('#imp-say')||document.querySelector('#imp .ie')).innerText"))
        big = os.path.join(SH, "grande.stl"); import struct
        if not os.path.exists(big):
            raw = open(f"{M}/caza_mm.stl", "rb").read(); n = struct.unpack("<I", raw[80:84])[0]; k = 2_000_000 // n; open(big, "wb").write(raw[:80] + struct.pack("<I", n * k) + raw[84:] * k)
        p2 = "window.planeImport.open();return 1"; p.js(p2); p.wait("document.querySelector('#imp-file')", 10); t = time.time(); files(p, [big]); ok("cancelar está a la vista enseguida", p.wait("document.querySelector('[data-a=cancel]')", 5)); shot(p, "espera_390"); click(p, "#imp [data-a=cancel]"); ok("cancelar vuelve a elegir", p.js("return window.planeImport.state().scr") == "pick", S(p)["scr"]); time.sleep(1); ok("y no revive", S(p)["scr"] == "pick"); os.remove(big); clean(p)
    finally: kill(p)


def grande():
    """3 millones de triángulos (150 MB no: el tope son 120 MB → 2,3 millones) y uno que obliga a reducir: tareas largas de la página, tiempos y memoria."""
    import struct; p = page(ui="full")
    try:
        raw = open(f"{M}/caza_mm.stl", "rb").read(); n = struct.unpack("<I", raw[80:84])[0]; big = os.path.join(SH, "grande2.stl"); mesh = os.environ.get("IMP_GRANDE")
        if not mesh: k = 1_200_000 // n; open(big, "wb").write(raw[:80] + struct.pack("<I", n * k) + raw[84:] * k); mesh = big
        p.js("window.__lt=[];new PerformanceObserver(l=>{for(const e of l.getEntries())window.__lt.push([Math.round(e.startTime),Math.round(e.duration)])}).observe({entryTypes:['longtask']});return 1"); t = time.time(); load(p, [mesh]); print(f"   abierto en {time.time() - t:.1f} s; tareas largas (ms):", p.js("return window.__lt.map(x=>x[1])")); p.js("window.__lt.length=0;return 1"); time.sleep(2.5); print("   aristas:", p.js("return window.__lt.map(x=>x[1])")); p.js("window.__lt.length=0;return 1"); t = time.time(); toB(p); print(f"   parecido en {time.time() - t:.1f} s:", p.js("return window.__lt.map(x=>x[1])"), S(p)["res"]); shot(p, "grande"); use(p); time.sleep(1.5); print("   guía:", G(p)); ok("abre uno grande", G(p)["tris"] <= 150000, G(p)); clean(p)
        if mesh == big: os.remove(big)
    finally: kill(p)


def primera():
    p = page(390, 844, first=True)
    try:
        ok("primera visita: galería abierta con la fila a la vista", p.wait("document.querySelector('#gal[open]')", 30) and seen(p, "#gal-model")); shot(p, "primera_390"); click(p, "#gal-model"); p.wait("document.querySelector('#imp-file')", 20); files(p, ["caza_mm.stl"]); p.wait("window.planeImport.state().scr==='A'", 40); ok("mide", toB(p)); use(p); time.sleep(1)
        ok("no sale la ventana de tamaño (lo cambiaría por uno de la lista)", not p.js("return [...document.querySelectorAll('dialog[open]')].map(e=>e.id).join()"), p.js("return [...document.querySelectorAll('dialog[open]')].map(e=>e.id).join()")); s = p.js("return window.plane.simple.state()"); ok("queda en el paso 1 con su avión", s["stage"] == 1 and not s["flow"] and p.js("return window.plane.design().name") == "My model", s); clean(p)
    finally: kill(p)
    p = page(390, 844, first=True)
    try:
        p.wait("document.querySelector('#gal[open]')", 30); click(p, "#gal-model"); p.wait("document.querySelector('#imp-file')", 20); files(p, ["caza_mm.stl"]); p.wait("window.planeImport.state().scr==='A'", 40); click(p, "#imp [data-a=guide]"); time.sleep(1); ok("guía en la primera visita: sigue eligiendo avión, y lo dice", p.js("return !!document.querySelector('#gal[open]')&&/pick the closest plane/i.test(document.querySelector('#gal-model').innerText)"), p.js("return document.querySelector('#gal-model').innerText")); shot(p, "primera_guia"); click(p, ".gal .gc[data-id=pylon],.gal .gc:nth-of-type(3)"); time.sleep(.3); click(p, ".gal .gfoot .big"); p.wait("document.querySelector('#s-start').open", 20); click(p, "#s-start [data-m=print3d]"); time.sleep(.8); p.wait(READY, 30); ok("la fila de la galería vuelve a su texto", "Import a 3D model" in p.js("return document.querySelector('#gal-model').textContent")); ok("y la guía es de ese avión", G(p)["visible"] and G(p)["home"] == p.js("return window.plane.design().assist.type"), G(p)); clean(p)
    finally: kill(p)


CHECK = """const root=document.querySelector(ROOT),out=[],W=innerWidth,V=innerHeight,vis=e=>{const b=e.getBoundingClientRect();return b.width>0&&b.height>0&&!e.closest('details:not([open])>:not(summary)')&&getComputedStyle(e).visibility!=='hidden'};if(!root)return ['no está '+ROOT];
for(const e of root.querySelectorAll('button,a,summary,input:not([type=file]),select')){if(!vis(e))continue;e.scrollIntoView({block:'nearest'});const b=e.getBoundingClientRect(),n=(e.id||e.dataset.a||e.dataset.c||e.tagName)+(e.dataset.v?':'+e.dataset.v:'');if(b.height<43.5||b.width<43.5)out.push(`${n} ${b.width.toFixed(0)}×${b.height.toFixed(0)}`);if(b.left<-1||b.right>W+1||b.top<-1||b.bottom>V+1)out.push(`${n} fuera (${b.left|0},${b.top|0},${b.right|0},${b.bottom|0})`);if(e.scrollWidth>e.clientWidth+1&&e.tagName!=='INPUT')out.push(`${n} no cabe el texto (${e.scrollWidth}>${e.clientWidth})`);const t=document.elementFromPoint(b.left+b.width/2,b.top+b.height/2);if(t&&!(e===t||e.contains(t))&&!e.disabled)out.push(`${n} tapado por ${t.id||t.className||t.tagName}`)}
for(const e of root.querySelectorAll('.ibody,.ip,#imp-3d'))if(e.scrollWidth>e.clientWidth+1)out.push('se sale a lo ancho: '+(e.id||e.className));return out"""


def tallas(spec):
    wh, lang, ui = spec; w, h = map(int, wh.split("x")); p = page(w, h, ui=ui, lang=lang); n = f"{w}_{lang}_{ui}"; chk = lambda what, root: ok(f"{n} {what}: nada tapado, ≥ 44 px, cabe", not (r := p.js(CHECK.replace("ROOT", json.dumps(root)))), r)
    try:
        p.js("window.planeImport.open();return 1"); p.wait("document.querySelector('#imp-file')", 20); time.sleep(.3); chk("elegir", "#imp"); shot(p, f"t_{n}_0"); load(p, ["biplano_metros.stl"]); time.sleep(.3); chk("colócalo", "#imp"); v = p.js("const b=document.querySelector('#imp-3d').getBoundingClientRect();return [b.width,b.height/innerHeight]"); ok(f"{n} la vista ocupa bastante ({v[1]:.2f} del alto)", v[1] >= (.445 if w <= 820 and h > 500 else .6), v); shot(p, f"t_{n}_1")
        toB(p); p.js("document.querySelectorAll('.iq').forEach(e=>{e.removeAttribute('name');e.open=true});return 1"); time.sleep(.2); chk("¿se parece?", "#imp"); p.js("document.querySelectorAll('.iq').forEach((e,i)=>{e.open=!i});document.querySelector('.ibody').scrollTop=0;return 1"); shot(p, f"t_{n}_2"); use(p); time.sleep(.5); chk("ficha", "#imp-chip"); shot(p, f"t_{n}_3")
        OVER = """const c=document.querySelector('#imp-chip').getBoundingClientRect(),out=[];for(const e of document.querySelectorAll('button,a,select,input,summary')){if(e.closest('#imp-chip,#toasts,dialog[open]'))continue;const b=e.getBoundingClientRect();if(b.width<2||b.height<2||!e.offsetParent)continue;const x=Math.min(b.right,c.right)-Math.max(b.left,c.left),y=Math.min(b.bottom,c.bottom)-Math.max(b.top,c.top);if(x>1&&y>1){const t=document.elementFromPoint(b.left+b.width/2,b.top+b.height/2);if(t&&(t.closest('#imp-chip')||e.contains(t)))out.push(e.id||e.className||e.innerText)}}return out"""
        r = p.js(OVER); ok(f"{n} la ficha no pisa ningún botón", not r, r)
        for m in ("foamboard", "partes", "print3d"):
            if m == "partes": p.js("const s=window.plane.simple;if(s.state().simple)s.act('parts');else window.plane.parts.open('layout');return 1")
            else: p.js(f"window.plane.parts.close();window.plane.method('{m}');return 1")
            time.sleep(1.2); p.wait(READY, 40); r = p.js(OVER); ok(f"{n} tampoco en {m}", not r, r); shot(p, f"t_{n}_{m}")
        p.js("const s=window.plane.simple;if(s.state().simple&&document.documentElement.classList.contains('s-parts'))s.act('parts');window.plane.parts.close();return 1"); time.sleep(.4)
        click(p, "#imp-chip [data-c=more]"); chk("ficha abierta", "#imp-chip"); shot(p, f"t_{n}_4"); clean(p, n)
        p.js("window.i18n.set(window.i18n.lang()==='es'?'en':'es');return 1"); ok(f"{n} cambia de idioma al vuelo", p.wait("/" + ("Remove" if lang == "es" else "Quitar") + "/.test(document.querySelector('#imp-chip').innerText)", 15))
    finally: kill(p)


if what.startswith("tallas:"): tallas(what.split(":")[1:])
else: globals()[what]()
end()
