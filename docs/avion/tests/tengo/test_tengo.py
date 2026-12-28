"""«Lo que ya tengo», el recorrido entero con el servidor público local: portada → «con lo que tengo» → apuntar → resultados → taller en cada material → equilibrio y compras dicen lo mismo → descargar; volver y cambiar; compartir (no viaja).
  python test_tengo.py [--raiz CARPETA] [--puerto 8340] [--fotos CARPETA] [--ready CARPETA] [prueba…]
Pruebas: impresora foamboard balsa · volver compartir comunidad varios cambios deshacer listos       (sin nada: todas). Cada una, un Chrome y alrededor de un minuto; con el PC cargado, más.
--raiz: el proyecto con lo de «tengo» ya puesto (por defecto, ../tree si existe; dentro del proyecto, su raíz). Arranca y cierra su propio servidor. --ready: una muestra de aviones ya hechos (deploy/precompute.py --only trainer --out …), para «listos».
Todo son cálculos: aquí no se mide si un avión vuela."""
import base64, io, json, os, re, shutil, signal, socket, subprocess, sys, tempfile, time, urllib.request, zipfile

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
A = sys.argv[1:]


def opt(k, d=""):
    if k not in A:
        return d
    i = A.index(k)
    v = A[i + 1]
    del A[i:i + 2]
    return v


R0 = next((r for r in (os.path.join(HERE, "../tree"), os.path.join(HERE, "../../../..")) if os.path.exists(os.path.join(r, "app/static/plane/tengo.js"))), ".")
ROOT, PORT, FOTOS, READY = os.path.abspath(opt("--raiz", R0)), int(opt("--puerto", "8340")), opt("--fotos"), opt("--ready")
MATERIAL, CUANTOS = opt("--material"), int(opt("--cuantos", "4"))
sys.path.insert(0, os.path.join(ROOT, "docs/avion/tests"))
from ui_cdp import Page  # noqa: E402
from zip_piezas import piezas  # noqa: E402
U, TMP = f"http://127.0.0.1:{PORT}", tempfile.mkdtemp(prefix="mech3d-tengo-")
bien, mal, srv = 0, [], None
signal.signal(signal.SIGTERM, lambda *_: sys.exit(1))      # (que se cierren el Chrome y el servidor)


def chk(c, m):
    global bien
    bien += bool(c)
    if not c:
        mal.append(m)
    print("  bien " if c else "  MAL  ", m, flush=True)
    return bool(c)


def servidor():
    global srv
    with socket.socket() as s:
        if s.connect_ex(("127.0.0.1", PORT)) == 0:
            sys.exit(f"el puerto {PORT} está ocupado: --puerto otro")
    py = os.path.join(ROOT, ".venv/bin/python")
    env = {**os.environ, "PORT": str(PORT), "HOST": "127.0.0.1", "MECH3D_READY": READY or "0", "MECH3D_WORK": TMP + "/w", "MECH3D_DATA": TMP + "/data", "MECH3D_TRUST_PROXY": "1", "PYTHONDONTWRITEBYTECODE": "1"}
    srv = subprocess.Popen(["nice", "-n", "15", py if os.path.exists(py) else sys.executable, "-m", "app.public"], cwd=ROOT, env=env, stdout=open(TMP + "/srv.log", "w"), stderr=subprocess.STDOUT, start_new_session=True)
    for _ in range(240):
        try:
            urllib.request.urlopen(U + "/workshop", timeout=5).read()
            return
        except OSError:
            time.sleep(.5)
    sys.exit("el servidor no arranca: " + open(TMP + "/srv.log").read()[-800:])


# ------------------------------------------------------------------ un navegador nuevo, como una persona
ESPIA = """window.__sale=[];window.__baja=[];{const f=window.fetch.bind(window);window.fetch=(i,o)=>{if(o&&o.body)__sale.push([String(i.url||i),typeof o.body==='string'?o.body:'?']);return f(i,o)};
const s=navigator.sendBeacon.bind(navigator);navigator.sendBeacon=(u,b)=>{if(b&&b.text)b.text().then(t=>__sale.push([u,t]));return true};
const c=HTMLAnchorElement.prototype.click;HTMLAnchorElement.prototype.click=function(){if(this.hasAttribute('download')&&/^blob:/.test(this.href)){const n=this.download;fetch(this.href).then(r=>r.arrayBuffer()).then(b=>{const u=new Uint8Array(b);let t='';for(let k=0;k<u.length;k+=32768)t+=String.fromCharCode(...u.subarray(k,k+32768));__baja.push([n,btoa(t)])})}return c.call(this)}}"""
LISTO = "window.plane&&plane.ready&&plane.ready()&&plane.simple&&plane.simple.stage"
CON = LISTO + "&&plane.design().assist.mio"


class Pg(Page):
    def goto(s, u):
        s.ws.call("Page.navigate", url=u)
        return u == "about:blank" or s.wait("document.readyState==='complete'", 60)

    def tap(s, sel):
        """un toque de verdad, en el centro de lo que se ve, y que nada lo tape"""
        r = None
        for _ in range(60):
            r = s.js(f"const e=[...document.querySelectorAll({json.dumps(sel)})].find(e=>e.offsetParent!==null||e.getClientRects().length);if(!e)return null;const b0=e.getBoundingClientRect();if(b0.top<0||b0.bottom>innerHeight)e.scrollIntoView({{block:'center',behavior:'instant'}});await new Promise(r=>setTimeout(r,70));const b=e.getBoundingClientRect(),x=b.left+b.width/2,y=b.top+b.height/2,t=document.elementFromPoint(x,y);return [x,y,!!t&&(e===t||e.contains(t)),t&&t.outerHTML.slice(0,90)]", raise_=False)
            if isinstance(r, list) and r[2]:
                break
            time.sleep(.2)
        else:
            raise RuntimeError(f"no se puede tocar {sel}: {r}")
        s.click_xy(r[0], r[1])
        time.sleep(.25)

    def foto(s, n):
        if FOTOS:
            os.makedirs(FOTOS, exist_ok=True)
            s.shot(os.path.join(FOTOS, n + ".png"))


def nuevo(w=390, h=844, lang="es", js=""):
    p = Pg("about:blank", w, h, mobile=w < 700, lang=lang, ui=None)
    p.ws.call("Network.setExtraHTTPHeaders", headers={"X-Real-IP": ".".join(str(b % 250 + 1) for b in os.urandom(4))})
    p.ws.call("Page.addScriptToEvaluateOnNewDocument", source=ESPIA + js)
    return p


def desde_portada(p, lang="es"):
    p.goto(U + ("/es" if lang == "es" else "/"))
    time.sleep(1)
    p.tap(".mio.big" if p.js("const e=document.querySelector('.mio:not(.big)');return !e||!e.offsetParent") else ".mio:not(.big)")
    chk(p.wait("document.querySelector('#tengo[open]')", 60) and p.js("return location.pathname") == "/workshop", "de la portada a la ventana")


def apunta(p, con, talla="2216", kv="1250", s="3", mah="2200", amp="40", servo="9g", hel=None):
    """como con el dedo: casilla, botón, «Listo»"""
    for k in con:
        p.tap(f"[data-a=con][data-v={k}]")
    if talla:
        p.tap(".tg-slot[data-v=motor]")
        p.tap(f'[data-a=talla][data-v="{talla}"]')
        if not p.js(f"return !!document.querySelector('[data-a=kv][data-v=\"{kv}\"][aria-pressed=true]')"):
            p.tap(f'[data-a=kv][data-v="{kv}"]')
        p.tap(".tg-ok")
    if mah:
        p.tap(".tg-slot[data-v=bat]")
        p.tap(f'[data-a=cel][data-v="{s}"]')
        p.tap(f'[data-a=bat][data-v="{mah}"]')
        p.tap(".tg-ok")
    if hel:
        p.tap(".tg-slot[data-v=hel]")
        p.tap(f'[data-a=hel][data-v="{hel}"]')
        p.tap(".tg-ok")
    if amp:
        p.tap(".tg-slot[data-v=esc]")
        p.tap(f'[data-a=esc][data-v="{amp}"]')
    if servo:
        p.tap(".tg-slot[data-v=servo]")
        p.tap(f'[data-a=servo][data-v="{servo}"]')


def elige(p, tipo, n=""):
    """abre la ficha, apunta lo que promete y entra al taller"""
    if p.js("return !!document.querySelector('.tg-pie [data-a=ir]')"):
        p.wait("/\\d/.test(document.querySelector('.tg-pie .tg-cta').textContent)", 15)
        p.tap(".tg-pie [data-a=ir]")
    p.wait("document.querySelector('.tg-lis h3')", 20)
    time.sleep(.4)
    p.js(f"for(let i=0;i<9&&!document.querySelector('[data-a=ver][data-v={tipo}]');i++){{const b=document.querySelector('.tg-lis [data-a=mas][aria-expanded=false]');if(!b)break;b.click()}}return 1")
    p.tap(f"[data-a=ver][data-v={tipo}]")
    f = p.js("""const u=performance.getEntriesByType('resource').map(e=>e.name).find(n=>/[\\/.]tengo\\.js/.test(n)),m=await import(u),{yo,ficha}=m.estado(),r=ficha.r,k=r.kit,D=document.querySelector('.tg-ficha');
      return {id:r.id,span:r.span,make:r.make,falta:r.falta,M:r.cifras.M,lead:r.cifras.lead,A:r.cifras.A,b:k.b,D:k.D,P:k.P,esc:k.esc,sv:k.sv,m:k.m&&{n:k.m.n,kv:k.m.kv,g:k.m.g,A:k.m.A,W:k.m.W,s:k.m.s},kA:k.A,Asafe:k.Asafe,tw:r.cifras.tw,txt:D.innerText,li:[...D.querySelectorAll('.tg-falta li')].map(e=>e.innerText)}""")
    p.foto(f"{n}ficha")
    p.tap(".tg-ficha>.tg-cta")
    chk(p.wait(CON, 90), f"«Usar este avión»: {f['id']} de {f['span'] / 10:.0f} cm en {f['make']}, con su equipo")
    p.wait(f"plane.method()==='{f['make']}'&&plane.simple.state().stage===2", 20)
    time.sleep(1)
    return f


def iguales(p, f, con):
    """el taller (diseño, equilibrio, «Armarlo») y «Lista de compra» dicen lo mismo que la ficha"""
    make = f["make"]
    if make == "foamboard":
        p.wait("plane.balance()&&!plane.balance().wait", 150)
    if make == "balsa":
        p.wait("plane.balsa.state().sheets&&plane.balance()&&plane.balance().wood", 150)
    p.js("plane.simple.stage(3);return 1")
    time.sleep(1.2)
    t = p.js("""const d=plane.design(),B=plane.balance(),L=shop.kit(),s=document.querySelector('#simple').innerText;return {span:d.wing.span,make:plane.method(),mio:d.assist.mio,mass:d.mass,M:B.M,tot:B.wood?B.M:B.M+B.ballast+B.aft,lead:B.ballast||-B.aft,cabe:B.cabe,g:B.E.batt.g,cg:B.cg,got:B.cgGot,say:B.say,panel:s,
      shop:L.map(x=>({cat:x.cat,name:x.name,qty:x.qty,mine:!!x.mine,note:x.note||'',why:x.why||''})),left:[...document.querySelectorAll('#simple .sh-i:not(.ok) input,#simple .sh-i input:not(:checked)')].map(e=>e.dataset.v),have:[...document.querySelectorAll('#simple .sh-i input:checked')].map(e=>e.dataset.v),ad:(document.querySelector('#simple .sh-ad')||{}).innerText||'',paid:[...document.querySelectorAll('#simple .sh-i a')].every(a=>/paid link|enlace pagado/.test(a.textContent)),links:document.querySelectorAll('#simple .sh-i a').length}""")
    p.foto(f"{make}_armarlo")
    chk(t["span"] == f["span"] and t["make"] == make, f"mismo avión: {t['span']} mm, {t['make']}")
    chk(t["g"] == f["b"]["g"] == t["mio"]["b"][2] and t["mio"]["b"][:2] == [f["b"]["s"], f["b"]["mah"]], f"equilibrio con su batería: {f['b']['s']}S {f['b']['mah']} mAh, {t['g']} g")
    chk(abs(t["tot"] - f["M"]) <= .1 * f["M"], f"peso: ficha {f['M']} g, taller {t['tot']:.0f} g")
    chk(abs(t["lead"] - f["lead"]) <= .1 * f["M"] and abs(t["lead"]) <= .12 * t["tot"], f"plomo: ficha {f['lead']} g, taller {t['lead']:.0f} g")
    chk(t["cabe"] is not False and (t["lead"] or abs(t["cg"] - t["got"]) < 6), f"la batería cabe y el centro queda en su sitio{', con su plomo' if t['lead'] else ''} ({t['got']:.0f} de {t['cg']:.0f} mm)")
    S = {x["cat"]: x for x in t["shop"]}
    q = {"hel": "prop", "esc": "esc", "bat": "batt", "servo": "servo", "motor": "motor"}
    need = {q[k]: n for k, n in f["falta"] if k in q}
    mine = {x["cat"] for x in t["shop"] if x["mine"]}
    chk(mine == {"motor", "prop", "esc", "batt", "servo"} - set(need), f"lo suyo sale marcado {sorted(mine)}; por comprar {sorted(need)}")
    chk(mine <= set(t["have"]) and not (set(need) & set(t["have"])), "y las casillas de «Lista de compra» dicen eso")
    chk(all(S[k]["qty"] == n for k, n in need.items()), f"las cantidades coinciden: {[(k, n, S[k]['qty']) for k, n in need.items()]}")
    if "prop" in need:
        w = re.findall(r"\d+(?:[.,]\d+)?", S["prop"]["name"].split("(")[0])
        chk([float(x.replace(",", ".")) for x in w[-2:]] == [f["D"], f["P"]], f"la hélice por comprar es la de la ficha: {S['prop']['name']}")
    if "esc" in need:
        chk(int(re.search(r"(\d+) ?A", S["esc"]["name"]).group(1)) >= f["esc"] - 1, f"el variador por comprar aguanta: {S['esc']['name']} ({f['esc']} A)")
    chk(("Amazon" in t["ad"]) and t["paid"], f"aviso de Amazon y «enlace pagado» ({t['links']} enlaces)")
    return t


def nada_sale(p, f, donde):
    """nada de lo que salió del navegador nombra el equipo"""
    out = p.js("return window.__sale")
    raw = json.dumps(out)
    chk(not re.search(r'mio\\*": ?\{|\\*"own\\*"|\\*"fn\\*"|mech3d\.tengo', raw), f"{donde}: no sale el equipo ({len(out)} envíos: {sorted({u.split('?')[0].replace(U, '') for u, _ in out})})")
    for u, b in out:
        try:
            o = json.loads(b)
        except ValueError:
            continue
        d = o.get("design", o) if isinstance(o, dict) else {}
        m = d.get("mass") if isinstance(d, dict) else None
        if isinstance(m, dict) and m.get("battery_g") == f["b"]["g"]:
            # puede ser casualidad: que la recomendada para ESE avión pese lo mismo que la suya (191 g es la 3S 2200, la más corriente)
            r = p.js("const u=performance.getEntriesByType('resource').map(e=>e.name).find(n=>/[\\/.]sizing\\.js/.test(n)),SZ=await (window.M3D_I?M3D_I('./sizing.js'):import(u)),d=" + json.dumps(d) + ";if(d.assist)delete d.assist.mio;const m={...d.mass};delete d.mass.battery_g;SZ.applyAuto(d,{});return [d.mass.battery_g,(d.assist||{}).type,d.wing.span,m.target_g]")
            chk(r[0] == m["battery_g"], f"{donde}: {u} lleva {m['battery_g']} g de batería y la recomendada de ese avión es de {r[0]} g {r[1:]}")


def baja(p, sel, espera, ext):
    p.js("window.__baja.length=0;return 1")
    p.tap(sel)
    DONDE = "[...document.querySelectorAll('dialog[open] button')].find(e=>/servidor|server/.test(e.innerText))"      # piezas 3D en un equipo con memoria: pregunta dónde calcularlas
    ok = p.wait("window.__baja.length||document.querySelector('.s-fail')||" + DONDE, espera)
    if p.js(f"const b={DONDE};if(!b)return false;b.click();return true"):
        ok = p.wait("window.__baja.length||document.querySelector('.s-fail')", espera)
    b = p.js("return window.__baja[0]||null")
    if not chk(ok and b and b[0].endswith(ext), f"se descarga un {ext} {'(' + b[0] + ')' if b else str(p.js('return (document.querySelector(`#simple`)||{}).innerText||``'))[:200]}"):
        return b"" if not b else base64.b64decode(b[1])
    return base64.b64decode(b[1])


def cierra(p, que):
    try:
        E = [e for e in p.errors if "favicon" not in e]
        chk(not E and not p.failed, f"{que}: consola limpia {E[:3]} {p.failed[:3]}")
    finally:
        p.close()


# ------------------------------------------------------------------ las pruebas
def t_impresora():
    p = nuevo()
    try:
        desde_portada(p)
        apunta(p, ["print3d"])
        f = elige(p, "trainer", "impresora_")
        iguales(p, f, ["print3d"])
        p.js("plane.simple.stage(2);return 1")
        time.sleep(1)
        if p.js("return plane.stats().not_fitting") > 0:
            p.tap('#simple [data-s="cut"]')
            time.sleep(2)
        z = baja(p, '#simple [data-s="zip"]', 540, ".zip")
        if z:
            Z = zipfile.ZipFile(io.BytesIO(z))
            N = Z.namelist()
            chk(Z.testzip() is None and len(piezas(Z)) > 5, f"el ZIP trae las piezas ({len(piezas(Z))} en {len(N)} archivos, {len(z) // 1024} KB)")
            for n in N:
                if n.lower().endswith((".txt", ".md", ".json", ".html")):
                    t = Z.read(n).decode("utf-8", "replace")
                    B = re.search(r"[^\n]*(cortafuegos|centro de la batería|borde delantero del ala, en el centro)[^\n]*", t)
                    if n.lower().endswith((".txt", ".md")):
                        chk("Armarlo" in t or not B, f"{n}: no da otro sitio para la batería{': ' + B.group(0)[:140] if B else ''}")
        nada_sale(p, f, "impresora")
    finally:
        cierra(p, "impresora")


def t_foamboard():
    p = nuevo(1366, 768, lang="en")
    try:
        desde_portada(p, "en")
        apunta(p, ["foamboard"])
        f = elige(p, "biplane", "foamboard_")
        t = iguales(p, f, ["foamboard"])
        p.js("plane.simple.stage(2);return 1")
        p.wait("plane.simple.state().sheets>0", 150)
        if p.js("return plane.simple.state().how") != "pdf":
            p.js("plane.simple.act('how','pdf');return 1")
        time.sleep(1)
        z = baja(p, '#simple .s-foot [data-s="pdf"]', 200, ".pdf")
        chk(z[:4] == b"%PDF" and len(z) > 20000, f"PDF de {len(z) // 1024} KB")
        by = p.js("return planeEngine.log.map(x=>x.path+' '+x.by)")
        chk(any("pdf" in x for x in by), f"lo calculó: {[x for x in by if 'foam' in x][-4:]}")
        if z and shutil.which("pdftotext"):
            q = subprocess.run(["pdftotext", "-", "-"], input=z, capture_output=True).stdout.decode("utf-8", "replace")
            L = [x for x in q.splitlines() if re.search(r"battery", x, re.I)]
            print("       el PDF dice:", L[:4], "| el taller:", (t["say"] or {}).get("text", "")[:120])
        nada_sale(p, f, "foamboard")
    finally:
        cierra(p, "foamboard")


def t_balsa():
    p = nuevo(1366, 768)
    try:
        desde_portada(p)
        apunta(p, ["balsa"], hel="9x4.5")
        f = elige(p, "trainer", "balsa_")
        chk(p.js("return plane.balsa.params().cut") == "laser", "balsa: con láser, como dijo")
        t = iguales(p, f, ["balsa"])
        d = p.js("return plane.balance().desde")
        chk(str(round(d)) in t["panel"], f"«Armarlo» enseña el sitio de la batería: {d:.0f} mm del cortafuegos")
        p.js("plane.simple.stage(2);return 1")
        time.sleep(1)
        z = baja(p, '#simple [data-s="balzip"]', 200, ".zip")
        if z:
            Z = zipfile.ZipFile(io.BytesIO(z))
            N = Z.namelist()
            chk(sum(n.endswith(".svg") for n in N) >= 1, f"el ZIP trae las planchas ({len(N)} archivos)")
            for n in N:
                if n.endswith((".txt", ".md")):
                    s = Z.read(n).decode("utf-8", "replace")
                    m = re.findall(r"[^\n]*(?:bater[ií]a|battery)[^\n]*", s, re.I)
                    K = [int(x) for l in m for x in re.findall(r"(\d+) mm (?:del cortafuegos|behind)", l)]
                    chk(not K or abs(K[0] - d) <= 1, f"{n}: la batería, donde dice el taller {m[:2]}")
        nada_sale(p, f, "balsa")
    finally:
        cierra(p, "balsa")


def t_volver():
    p = nuevo()
    try:
        desde_portada(p)
        apunta(p, ["print3d"])
        f = elige(p, "trainer")
        a = p.js("return [plane.design().assist.mio.b,plane.design().mass.target_g]")
        # del taller, «Cambiar»: otra batería y el mismo avión
        p.js("plane.simple.stage(1);return 1")
        p.tap('.tg-fila [data-tengo="1"]')
        p.wait("document.querySelector('#tengo[open]')", 30)
        p.tap('.tg-res [data-a=hoja][data-v=bat]')
        p.tap("[data-a=batq]")
        p.tap('[data-a=cel][data-v="3"]')
        p.tap('[data-a=bat][data-v="1500"]')
        p.tap(".tg-ok")
        g = elige(p, "trainer")
        chk(p.wait("plane.design().assist.mio.b[1]===1500", 20), f"otra batería: {a[0][1]} → 1500 mAh")
        t = iguales(p, g, ["print3d"])
        chk(t["g"] == t["mio"]["b"][2] != a[0][2] and (t["mass"]["target_g"] < a[1] or t["span"] != f["span"]), f"y se nota: batería de {a[0][2]} → {t['g']} g, peso para las medidas {a[1]} → {t['mass']['target_g']} g")
        # otro día: por la portada, lo apuntado sigue ahí; cambia de material
        p.goto(U + "/es")
        time.sleep(1)
        p.tap(".mio.big")
        p.wait("document.querySelector('#tengo[open]')", 60)
        chk(p.js("return document.querySelectorAll('.tg-slot.on').length") == 4, "al volver, lo apuntado sigue ahí")
        p.tap("[data-a=con][data-v=print3d]")
        p.tap("[data-a=con][data-v=foamboard]")
        h = elige(p, "biplane")
        chk(p.wait("plane.method()==='foamboard'&&plane.design().assist.type==='biplane'", 30), "ahora un biplano de foamboard")
        # cambiar el tamaño en el taller: el equipo se vuelve a mirar y las compras siguen a la ficha
        p.js("plane.simple.stage(1);return 1")
        p.wait("document.querySelector('.tg-fila')", 10)
        p.tap(".tg-fila [data-tengo=no]")
        time.sleep(1.5)
        chk(p.js("return !plane.design().assist.mio&&!shop.kit().some(x=>x.mine)"), "«Quitar»: equipo recomendado y nada marcado en compras")
        chk(p.js("return !!localStorage.getItem('mech3d.tengo')"), "pero lo apuntado se conserva para otra vez")
        nada_sale(p, f, "volver")
        nada_sale(p, h, "volver")
    finally:
        cierra(p, "volver")


def limpio(p, f, donde):
    """el que lo recibe: el mismo avión, con el equipo recomendado"""
    t = p.js("const d=plane.design();return {mio:'mio' in d.assist,span:d.wing.span,type:d.assist.type,b:d.mass.battery_g,mine:shop.kit().filter(x=>x.mine).length,fila:!!document.querySelector('.tg-fila'),ls:Object.keys(localStorage).filter(k=>/tengo/.test(k))}")
    chk(not t["mio"] and not t["mine"] and not t["fila"] and not t["ls"] and t["span"] == f["span"] and t["type"] == f["id"] and t["b"] != f["b"]["g"], f"{donde}: el mismo avión sin el equipo (batería {f['b']['g']} → {t['b']} g)")


def t_compartir():
    p = nuevo(js="navigator.share=undefined;navigator.clipboard.writeText=async(t)=>{window.__copia=t};")
    u = ""
    try:
        desde_portada(p)
        apunta(p, ["print3d"])
        f = elige(p, "trainer")
        p.js("document.querySelector('#b-share').click();return 1")
        p.wait("document.querySelector('#h-compartir [data-k=cp]')", 15)
        p.js("document.querySelector('#h-compartir [data-k=cp]')?.click();return 1")
        chk(p.wait("window.__copia", 30), "«Compartir» copia el enlace")
        u = p.js("return window.__copia")
        # sugerencias, con «adjuntar mi avión»
        p.js("community.open();return 1")
        time.sleep(.8)
        p.js("const F=document.querySelector('#cm form')||document.querySelector('dialog[open] form');F.querySelector('textarea').value='prueba local del recorrido';F.elements.design.checked=true;F.requestSubmit();return 1")
        time.sleep(2)
        nada_sale(p, f, "sugerencia")
        chk(any("/feedback" in x[0] for x in p.js("return __sale")), "la sugerencia con el avión salió")
        # el archivo .json que se guarda sí lo lleva: es su copia
        chk(p.js("return !!JSON.parse(JSON.stringify(plane.design())).assist.mio"), "su copia sí lo conserva")
    finally:
        cierra(p, "compartir")
    q = nuevo(1366, 768)
    try:
        q.goto(u)
        chk(q.wait(LISTO + "&&plane.design().assist.type==='trainer'", 60), "otra persona abre el enlace")
        time.sleep(1)
        limpio(q, f, "enlace")
    finally:
        cierra(q, "quien recibe el enlace")
    en_disco("enlace y sugerencia")


def en_disco(donde):
    """lo que queda guardado en el servidor"""
    n, sucio = 0, []
    for d, _, F in os.walk(TMP):
        for x in F:
            t = open(os.path.join(d, x), "rb").read()
            n += 1
            if re.search(rb'mio\\*": ?\{|X2216|\\*"own\\*"', t):
                sucio.append(x)
    chk(not sucio, f"{donde}: en el disco del servidor no hay nada del equipo ({n} archivos) {sucio[:3]}")


def t_comunidad():
    p = nuevo()
    try:
        desde_portada(p)
        apunta(p, ["print3d"])
        f = elige(p, "stol")
        p.wait("window.shared", 30)
        p.js("document.querySelector('#sh-menu').click();return 1")
        chk(p.wait("document.querySelector('#sh-pub[open]')", 30), "se abre «Publicar»")
        name = f"Prueba {int(time.time()) % 100000}"
        p.js(f"for(const [k,v] of [['plane','{name}'],['nick','Prueba']]){{const e=document.querySelector(`#sh-pub input[name=${{k}}]`);if(e){{e.value=v;e.dispatchEvent(new Event('input',{{bubbles:true}}))}}}};document.querySelector('#sh-pub [value=making]').click();return 1")
        time.sleep(.4)
        p.js("document.querySelector('#sh-pub .go').click();return 1")
        chk(p.wait("document.querySelector('#sh-pub h2')&&/ublicad/.test(document.querySelector('#sh-pub h2').innerText)", 30), "publicado: " + str(p.js("return (document.querySelector('#sh-pub')||{}).innerText||''"))[:80].replace("\n", " "))
        nada_sale(p, f, "comunidad")
        chk(any("/shared" in x[0] for x in p.js("return __sale")), "salió hacia la Comunidad")
        J = json.load(urllib.request.urlopen(U + "/api/plane/shared"))
        i = next((x["id"] for x in next(v for v in J.values() if isinstance(v, list)) if x.get("name") == name), None)
    finally:
        cierra(p, "comunidad")
    en_disco("comunidad")
    if chk(i, "está en la lista de la Comunidad"):
        q = nuevo(1366, 768)
        try:
            q.goto(f"{U}/workshop#a={i}")
            chk(q.wait(LISTO + f"&&plane.design().assist.origin==='{i}'", 60), "otra persona lo abre en su taller")
            time.sleep(1)
            limpio(q, f, "comunidad")
        finally:
            cierra(q, "quien lo abre")


def t_varios():
    """motores de menos, turbina, planeador, batería que no va: ficha y compras de acuerdo"""
    CASOS = [("un motor para un bimotor", "twin", {"con": ["print3d"], "motor": {"id": "x2216_1250", "talla": "2216", "kv": 1250}, "n": 1, "bat": [{"s": 3, "mah": 3000}], "esc": 40, "servo": "9g"}),
             ("dos motores para el bimotor", "twin", {"con": ["print3d"], "motor": {"id": "x2216_1250", "talla": "2216", "kv": 1250}, "n": 2, "bat": [{"s": 3, "mah": 3000}], "esc": 40, "servo": "9g", "hel": [[9, 4.5]]}),
             ("sólo la batería", "trainer", {"con": ["print3d"], "bat": [{"s": 3, "mah": 2200}]}),
             ("planeador sin motor", "glider", {"con": ["print3d"], "bat": [{"s": 2, "mah": 850}], "servo": "5g"}),
             ("turbina", "jet_edf", {"con": ["print3d"], "motor": {"edf": 64, "s": 4}, "bat": [{"s": 4, "mah": 2200}], "esc": 80}),
             ("EMAX MT1806", "trainer", {"con": ["foamboard"], "motor": {"id": "mt1806", "talla": "1806", "kv": 2280}, "bat": [{"s": 3, "mah": 850}], "esc": 20, "servo": "5g"})]
    p = nuevo(1366, 768)
    try:
        p.goto(U + "/workshop#tengo")
        p.wait(LISTO, 90)
        for nom, tipo, yo in CASOS:
            print("  --", nom, flush=True)
            p.js("const D=document.querySelector('#tengo[open]');if(D)D.querySelector('.tg-top [data-a=x]').click();await new Promise(r=>setTimeout(r,200));if(document.querySelector('#gal[open]'))plane.gallery.close();localStorage.setItem('mech3d.tengo'," + json.dumps(json.dumps(yo)) + ");tengo.abrir();return 1")
            p.wait("document.querySelector('#tengo[open]')", 30)
            time.sleep(.5)
            f = elige_directo(p, tipo)
            if not f:
                chk(False, f"{nom}: {tipo} no sale")
                continue
            S = p.js("return shop.kit().map(x=>({cat:x.cat,name:x.name,q:x.q,qty:x.qty,mine:!!x.mine}))")
            q = {"hel": "prop", "esc": "esc", "bat": "batt", "servo": "servo", "motor": "motor", "edf": "edf"}
            need = {q[k]: n for k, n in f["falta"] if k in q}
            otros = [x for x in S if x["cat"] in q.values()]
            chk({x["cat"]: x["qty"] for x in otros if not x["mine"]} == need, f"{nom}: falta {need}; compras {[(x['qty'], x['name'], 'tuyo' if x['mine'] else 'comprar') for x in otros]}")
            t = p.js("const B=plane.balance();return [B.wait?null:B.M+B.ballast+B.aft,B.cabe,B.E.batt.g]") if f["make"] == "print3d" else None
            if t:
                chk(abs(t[0] - f["M"]) <= .1 * f["M"] and t[1] is not False and t[2] == f["b"]["g"], f"{nom}: peso {f['M']} / {t[0]:.0f} g, batería {t[2]} g")
    finally:
        cierra(p, "varios")


ABRE_TODO = "for(let i=0;i<9;i++){const b=document.querySelector('.tg-lis [data-a=mas][aria-expanded=false]');if(!b)break;b.click()}return 1"


def elige_directo(p, tipo):
    p.js(ABRE_TODO)
    if not p.js(f"const e=document.querySelector('[data-a=ver][data-v={tipo}]');if(!e)return false;e.click();return true"):
        return None
    f = p.js("const u=performance.getEntriesByType('resource').map(e=>e.name).find(n=>/[\\/.]tengo\\.js/.test(n)),m=await import(u),r=m.estado().ficha.r;return {id:r.id,span:r.span,make:r.make,falta:r.falta,M:r.cifras.M,lead:r.cifras.lead,b:r.kit.b,receta:m.estado().ficha.si.map(q=>q.k)}")
    p.js("document.querySelector('.tg-ficha>.tg-cta').click();return 1")
    p.wait(CON + f"&&plane.design().assist.type==='{tipo}'&&plane.design().assist.mio.b[1]==={f['b']['mah']}", 60)
    p.wait("plane.simple.state().stage===2", 10)
    if f["receta"]:
        p.wait("plane.design().assist.mio.r", 20)
    time.sleep(1.2)
    p.wait("plane.ready()", 20)
    return f


def t_cambios():
    """aviones cambiados para su equipo, en cada material: el taller da el peso, el plomo, el veredicto y las compras de la ficha. --material foamboard: sólo ése"""
    A2212, X = {"id": "a2212_1000", "talla": "2212", "kv": 1000}, {"id": "x2216_1250", "talla": "2216", "kv": 1250}
    CASOS = [("kit 2212 con 3S", {"con": ["print3d"], "motor": A2212, "bat": [{"s": 3, "mah": 2200}], "esc": 30, "servo": "9g"}), ("kit 2212 con 2S", {"con": ["print3d"], "motor": A2212, "bat": [{"s": 2, "mah": 1300}], "esc": 30, "servo": "9g"}),
             ("PLA normal", {"con": ["print3d"], "fil": "pla", "motor": X, "bat": [{"s": 3, "mah": 2200}], "esc": 40, "servo": "9g"}), ("foamboard", {"con": ["foamboard"], "motor": {"id": "mt1806", "talla": "1806", "kv": 2280}, "bat": [{"s": 3, "mah": 850}], "esc": 20, "servo": "5g"}),
             ("balsa", {"con": ["balsa"], "motor": A2212, "bat": [{"s": 3, "mah": 2200}], "esc": 30, "servo": "9g"})]
    if MATERIAL:
        CASOS = [c for c in CASOS if c[1]["con"] == [MATERIAL]]
    p, D = nuevo(1366, 768), []
    try:
        p.goto(U + "/workshop#tengo")
        p.wait(LISTO, 90)
        for nom, yo in CASOS:
            ya = set()
            for _ in range(CUANTOS):
                p.js("const D=document.querySelector('#tengo[open]');if(D)D.querySelector('.tg-top [data-a=x]').click();await new Promise(r=>setTimeout(r,200));if(document.querySelector('#gal[open]'))plane.gallery.close();localStorage.setItem('mech3d.tengo'," + json.dumps(json.dumps(yo)) + ");tengo.abrir({ver:true});return 1")
                p.wait("document.querySelector('#tengo[open] .tg-lis h3')", 30)
                time.sleep(.5)
                L = p.js("const u=performance.getEntriesByType('resource').map(e=>e.name).find(n=>/[\\/.]tengo\\.js/.test(n)),m=await import(u);return m.estado().L.filter(r=>r.st!=='no'&&(r.receta||[]).length).map(r=>[r.id,r.receta.map(q=>q.k)])")
                L = [x for x in L if x[0] not in ya]
                if not L:
                    break
                tipo = max(L, key=lambda x: len({y for y in x[1]} - {y for z in ya for y in (z if isinstance(z, tuple) else ())}) * 10 + len(x[1]))      # los que traen cambios que aún no se han mirado
                ya |= {tipo[0], tuple(tipo[1])}
                p.js("window.__sale.length=0;return 1")
                f = elige_directo(p, tipo[0])
                t = f"{nom}: {f['id']} {f['span'] / 10:.0f} cm {f['make']} [{', '.join(f['receta'])}]"
                if f["make"] == "foamboard":
                    p.wait("plane.balance()&&!plane.balance().wait", 90)
                if f["make"] == "balsa":
                    p.wait("plane.balsa.state().sheets&&plane.balance()&&plane.balance().wood", 90)
                p.wait("document.querySelector('#equipo .eq-t')&&document.querySelector('#equipo .eq-t').textContent.length>3", 40)
                b = p.js("const d=plane.design(),B=plane.balance();return {make:plane.method(),span:d.wing.span,wait:!!B.wait,M:B.wood?B.M:B.M+B.ballast+B.aft,lead:B.ballast||-B.aft,cabe:B.cabe,v:document.querySelector('#equipo .eq-t')?.textContent||'',m:d.engines?d.engines.layout:'',fila:document.querySelector('.tg-fila p')?.innerText||''}")
                dM, dL = b["M"] / f["M"] - 1, b["lead"] - f["lead"]
                D.append((abs(dM), t))
                chk(b["make"] == f["make"] and abs(b["span"] - f["span"]) < 1 and not b["wait"], f"{t}: se abre así")
                chk(abs(dM) <= .08 and abs(dL) <= .06 * f["M"] and b["cabe"] is not False, f"{t}: peso {f['M']} → {b['M']:.0f} g ({dM * 100:+.1f} %), plomo {f['lead']} → {b['lead']:.0f} g, cabe {b['cabe']}")
                chk(re.match("Bien|Pide|Mira", b["v"]), f"{t}: el taller dice «{b['v']}»")
                S = p.js("return shop.kit().map(x=>({cat:x.cat,name:x.name,qty:x.qty,mine:!!x.mine}))")
                q = {"hel": "prop", "esc": "esc", "bat": "batt", "servo": "servo", "motor": "motor", "edf": "edf"}
                need = {q[k]: n for k, n, *_ in f["falta"] if k in q}
                got = {x["cat"]: x["qty"] for x in S if x["cat"] in q.values() and not x["mine"]}
                got.update({"prop": got["prop"] + x["qty"] for x in S if x["cat"] == "rprop" and "prop" in got})      # (dos cuerpos: una de las dos es la inversa)
                chk(got == need, f"{t}: por comprar {need}{'' if got == need else f'; la lista dice {got}'}")
                nada_sale(p, f, t)
        if D:
            print("       lo que más se aparta en peso:", *(f"{100 * a:.1f} % {t}" for a, t in sorted(D, reverse=True)[:3]), sep="\n         ")
    finally:
        cierra(p, "cambios")


def t_deshacer():
    """en el taller: quitar sólo el material, y luego todo; lo que la persona ha tocado después se queda"""
    yo = {"con": ["print3d"], "motor": {"id": "a2212_1000", "talla": "2212", "kv": 1000}, "bat": [{"s": 2, "mah": 1300}], "esc": 30, "servo": "9g"}
    p = nuevo(1366, 768)
    try:
        p.goto(U + "/workshop#tengo")
        p.wait(LISTO, 90)
        p.js("document.querySelector('#tengo .tg-top [data-a=x]').click();await new Promise(r=>setTimeout(r,300));if(document.querySelector('#gal[open]'))plane.gallery.close();localStorage.setItem('mech3d.tengo'," + json.dumps(json.dumps(yo)) + ");tengo.abrir({ver:true});return 1")
        p.wait("document.querySelector('#tengo[open] .tg-lis h3')", 30)
        time.sleep(.5)
        L = p.js("const u=performance.getEntriesByType('resource').map(e=>e.name).find(n=>/[\\/.]tengo\\.js/.test(n)),m=await import(u);return m.estado().L.filter(r=>r.st!=='no'&&(r.receta||[]).some(q=>q.k==='make')&&r.receta.length>1).map(r=>[r.id,r.receta.map(q=>[q.k,q.v,q.a])])")
        if not chk(L, "hay aviones que salen cambiando de material"):
            return
        tipo, R = max(L, key=lambda x: len(x[1]))
        f = elige_directo(p, tipo)
        V = "const d=plane.design();return {make:plane.method(),r:((d.assist.mio||{}).r||[]).map(q=>q[0]),span:d.wing.span,c1:(d.paint||{}).c1,mio:!!d.assist.mio}"
        chk(p.js(V)["make"] == f["make"], f"{tipo} entra en {f['make']}")
        p.js("plane.set('paint.c1','#123456');plane.simple.stage(1);return 1")
        p.wait("document.querySelector('.tg-cb [data-k=make]')", 15)
        time.sleep(1)
        p.js("[...document.querySelectorAll('.tg-cb [data-k=make]')].find(e=>e.offsetParent).click();return 1")
        a = next(q[2] for q in R if q[0] == "make")
        ok = p.wait(f"plane.method()==='{a}'&&(plane.design().assist.mio.r||[]).length==={len(R) - 1}", 25)
        v = p.js(V)
        chk(ok and "make" not in v["r"] and v["c1"] == "#123456" and v["span"] == f["span"], f"sin el cambio de material: {v}")
        time.sleep(1.5)
        p.js("[...document.querySelectorAll('.tg-cb [data-tengo]')].filter(e=>e.offsetParent).pop().click();return 1")
        p.wait("!(plane.design().assist.mio.r||[]).length&&plane.ready()", 25)
        v = p.js(V)
        chk(not v["r"] and v["mio"] and v["c1"] == "#123456" and v["span"] == next((q[2] for q in R if q[0] == "span"), f["span"]), f"«Deshacer todos»: su tamaño, con su equipo y su pintura {v}")
        time.sleep(2)
        print("       y avisa:", p.js("return (document.querySelector('.tg-fila p')||{}).innerText"))
        p.js("plane.undo();return 1")
        time.sleep(1)
        chk(len(p.js(V)["r"]) >= 1, "y con la flecha de deshacer del taller vuelven")
    finally:
        cierra(p, "deshacer")


def t_listos():
    """con aviones ya hechos: el de su equipo no usa ninguno; al quitarlo, sí"""
    if not READY:
        print("   (sin --ready: se salta)")
        return
    p = nuevo(1366, 768, lang="en")
    try:
        p.goto(U + "/workshop#tengo")
        p.wait("document.querySelector('#tengo[open]')", 60)
        apunta(p, ["foamboard"])
        f = elige(p, "trainer")
        p.wait("plane.simple.state().sheets>0", 150)
        r = p.js("return [planeEngine.log.map(x=>x.by),performance.getEntriesByType('resource').map(e=>e.name).filter(n=>/\\/r\\//.test(n)).length]")
        chk("ready" not in r[0], f"con su equipo no sale de los ya hechos {sorted(set(r[0]))}")
        p.goto("about:blank")
        p.goto(U + "/workshop#new=trainer&make=foamboard")
        p.wait(LISTO + "&&!plane.design().assist.mio&&plane.simple.state().sheets>0", 90)
        time.sleep(1)
        r = p.js("return planeEngine.log.map(x=>x.path+' '+x.by)")
        chk("/api/plane/foam ready" in r, f"el recomendado, sí {r[:4]}")
    finally:
        cierra(p, "listos")


T = {k[2:]: v for k, v in list(globals().items()) if k.startswith("t_")}
QUE = A or list(T)
if set(QUE) - set(T):
    sys.exit(__doc__)
servidor()
try:
    for k in QUE:
        t0, m0 = time.time(), len(mal)
        print(k, flush=True)
        try:
            T[k]()
        except Exception as e:  # noqa: BLE001
            chk(False, f"{k} se cortó: {e!r}"[:600])
        print(f"{'BIEN' if len(mal) == m0 else 'MAL '} {k} ({time.time() - t0:.0f} s)", flush=True)
    L = open(TMP + "/srv.log").read()
    chk("Traceback" not in L, "el servidor no dio errores " + L[L.find("Traceback"):][:300] * ("Traceback" in L))
finally:
    try:
        os.killpg(srv.pid, signal.SIGTERM)
        srv.wait(15)
    except (OSError, subprocess.TimeoutExpired):
        pass
    shutil.rmtree(TMP, ignore_errors=True)
print(f"{bien} bien, {len(mal)} mal", *mal, sep="\n  ")
sys.exit(bool(mal))
