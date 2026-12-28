"""«Lo que ya tengo» con Chrome, como una persona: entradas, ventana, teclado, lector, sin sitio para guardar, borrar, taller, compras, privacidad.
  python docs/avion/tests/tengo/ui_tengo.py http://127.0.0.1:8340/ [partes, por defecto todas: abcdefghijkl] [carpeta para las fotos]
La página, como versión pública (app.public). Cada parte tarda menos de un minuto; un Chrome cada vez."""
import json, os, re, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from ui_cdp import Page  # noqa: E402
U = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8340/"
WHICH = sys.argv[2] if len(sys.argv) > 2 else "abcdefghijkl"
OUT = sys.argv[3] if len(sys.argv) > 3 else ""
bad = n = 0


def chk(c, m):
    global bad, n
    n += 1
    bad += not c
    print("bien" if c else "MAL ", m, flush=True)
    return c


class Pg(Page):
    def goto(s, u):
        s.ws.call("Page.navigate", url=u)
        return u == "about:blank" or s.wait("document.readyState==='complete'", 40)

    def todos(s):
        """abre los grupos plegados y los «Ver N más»: los 38 a la vista"""
        s.js("for(let i=0;i<9;i++){const b=document.querySelector('.tg-lis [data-a=mas][aria-expanded=false]');if(!b)break;b.click()}return 1")

    def click(s, sel, **k):                                     # (recién llegada, la página aún puede estar moviéndose)
        if sel.startswith("[data-a=ver][data-v=") and s.wait("document.querySelector('.tg-lis h3')", 10) and not s.js(f"return !!document.querySelector({json.dumps(sel)})"):
            s.todos()
        for i in range(20):
            try:
                return super().click(sel, **k)
            except RuntimeError as e:
                if i == 19:
                    raise
                time.sleep(.25)

    def foto(s, name):
        if OUT:
            s.shot(os.path.join(OUT, name + ".png"))


YO = {"v": 1, "con": ["print3d"], "motor": {"id": "x2216_1250", "talla": "2216", "kv": 1250}, "bat": [{"s": 3, "mah": 2700}], "esc": 40, "servo": "9g"}
OPEN = "document.querySelector('#tengo[open]')"
LISTO = "window.plane&&plane.ready&&plane.ready()&&plane.simple&&plane.simple.stage"


def nueva(w=390, h=844, yo=None, js="", lang="es"):
    p = Pg("about:blank", w, h, mobile=w < 900, lang=None, ui=None)
    p.ws.call("Page.addScriptToEvaluateOnNewDocument", source=f"try{{localStorage.getItem('mech3d.plane.lang')||localStorage.setItem('mech3d.plane.lang','{lang}');" + (f"if(!sessionStorage.z){{sessionStorage.z=1;localStorage.setItem('mech3d.tengo',{json.dumps(json.dumps(yo))})}}" if yo else "") + "}catch(e){}" + js)
    return p


def foco(p):
    return p.js("const e=document.activeElement;return e?[e.tagName,e.dataset.a||e.dataset.n||e.id||'',e.dataset.v||'',(e.getAttribute('aria-label')||e.textContent||'').trim().slice(0,60)]:null")


MEDIDAS = """const D=document.querySelector('#tengo'),W=innerWidth,H=innerHeight,out=[];const inerte=(e)=>e.closest('[inert]');
for(const e of D.querySelectorAll('button,input')){if(inerte(e))continue;const r=e.getBoundingClientRect();if(!r.width)continue;if(r.height<43.5||r.width<43.5)out.push('chico '+Math.round(r.width)+'x'+Math.round(r.height)+' '+(e.dataset.a||e.dataset.n)+' '+e.textContent.slice(0,20));
 if(!e.closest('.tg-res,.tg-cats')&&(r.left<-1||r.right>W+1))out.push('fuera '+(e.dataset.a||e.dataset.n)+' '+Math.round(r.left)+'-'+Math.round(r.right));if(e.scrollWidth>e.clientWidth+1&&e.tagName==='BUTTON')out.push('cortado '+e.textContent.slice(0,30));}
for(const e of D.querySelectorAll('.tg-izq,.tg-der,.tg-hb,.tg-fb'))if(e.scrollWidth>e.clientWidth+1)out.push('desborda '+e.className+' '+e.scrollWidth+'>'+e.clientWidth);
const c=D.querySelector('.tg-hoja footer button.tg-ok,.tg-ficha>.tg-cta')||D.querySelector('.tg-pie .tg-cta');if(c){const r=c.getBoundingClientRect();if(r.bottom>H+1)out.push('botón principal fuera de la pantalla');}
return out"""


def nombres(p):
    """lo que oye un lector de pantalla: botones, campos y ventanas sin nombre"""
    t = p.ws.call("Accessibility.getFullAXTree")["result"]["nodes"]
    p.pump()
    r = {"sin": [], "roles": {}}
    for x in t:
        if x.get("ignored"):
            continue
        role, nm = (x.get("role") or {}).get("value"), ((x.get("name") or {}).get("value") or "").strip()
        r["roles"].setdefault(role, []).append(nm)
        if role in ("button", "slider", "spinbutton", "dialog", "group", "link", "image") and not nm:
            r["sin"].append(role)
    return r


if "a" in WHICH:      # portada → ventana → cerrar vuelve; elegir; el enlace va limpio; recargar conserva; «Cambiar»
    for lang, home, ww, hh in (("es", "es", 390, 844), ("en", "", 1366, 768)):
        p = nueva(ww, hh, YO, lang=lang)
        try:
            p.goto(U + home); time.sleep(1.5)
            chk(not [e for e in p.js("return performance.getEntriesByType('resource').map(e=>e.name)") if "tengo" in e], f"[{lang}] la portada no baja nada de esto")
            chk(p.js("const e=document.querySelector('.mio');return e.offsetHeight>=44&&document.querySelector('.mio.big').offsetHeight>=44"), "las dos puertas están y miden 44 px o más")
            p.click(".mio:not(.big)"); chk(p.wait(OPEN, 40), "el enlace abre la ventana"); p.wait(LISTO, 60); time.sleep(1)
            chk(p.js("return !document.querySelector('#gal[open]')&&!!document.querySelector('#tengo[open]')"), "la galería no se pone encima"); chk(p.js("return document.querySelector('#tengo').lang") == lang, "en su idioma")
            p.click(".tg-top [data-a=x]"); chk(p.wait(f"location.pathname==='/{home}'", 15), "cerrar sin elegir vuelve al inicio")
            p.wait("document.querySelector('.mio.big')"); p.js("document.querySelector('.mio.big').scrollIntoView({behavior:'instant',block:'center'});return 1"); time.sleep(.6); p.click(".mio.big"); p.wait(OPEN, 40)
            if ww < 900:
                p.click("[data-a=ir]"); chk(foco(p)[1] == "tg-h", "al ver los aviones, el foco va al título")
            p.click("[data-a=ver][data-v=biplane]"); time.sleep(.2); r = p.js("return document.querySelector('#tg-fn').textContent"); p.foto(f"ficha_{lang}"); p.click(".tg-ficha>.tg-cta")
            chk(p.wait(LISTO + "&&plane.design().assist.mio", 60), f"al taller con «{r}» y su equipo"); time.sleep(1.5)
            r = p.js("const d=plane.design(),h=await plane.simple.link(),u=h.slice(3);const b=Uint8Array.from(atob(u.replace(/^[a-z0-9]\\./,'').replace(/-/g,'+').replace(/_/g,'/')),c=>c.charCodeAt(0));const t=await new Response(new Blob([b]).stream().pipeThrough(new DecompressionStream('deflate-raw'))).text();const e=JSON.parse(t);return {mio:d.assist.mio,m:d.mass,em:e.mass,ea:e.assist,s:[d.wing.span,e.wing.span],raw:t.includes('mio'),va:localStorage.getItem('mech3d.tengo.va'),stage:plane.simple.state().stage,M:Math.round(plane.balance().M)}")
            chk(not r["raw"] and "mio" not in r["ea"] and r["em"]["battery_g"] != r["m"]["battery_g"] and r["s"][0] == r["s"][1], f"el enlace, sin el equipo (batería {r['m']['battery_g']} → {r['em']['battery_g']} g)")
            chk(r["va"] is None and r["stage"] == 2 and r["m"]["battery_g"] == r["mio"]["b"][2], "encargo borrado, en «Hacerlo», con su batería")
            p.js("location.reload();return 1"); time.sleep(2); chk(p.wait(LISTO + "&&plane.design().assist.mio", 60) and p.js("return Math.round(plane.balance().M)") == r["M"], f"al recargar sigue igual ({r['M']} g)")
            p.js("plane.simple.stage(1);return 1"); p.wait("document.querySelector('.tg-fila [data-tengo=\"1\"]')"); time.sleep(1.2); p.foto(f"taller_{lang}"); chk(p.js("return !document.querySelector('.tg-fila p')"), "en «Tu avión», su equipo y ningún aviso"); p.click(".tg-fila [data-tengo='1']"); chk(p.wait("document.querySelector('#tengo[open] .tg-der [data-a=ver]')", 20), "«Cambiar» abre sus aviones")
            p.key("Escape"); time.sleep(.2); p.key("Escape"); time.sleep(.3); chk(p.js("return !document.querySelector('#tengo[open]')&&location.pathname==='/workshop'"), "y al cerrar se queda en el taller")
            chk(not p.errors and not p.failed, f"consola limpia {p.errors[:3]} {p.failed[:3]}")
        finally:
            p.close()

if "b" in WHICH:      # galería y menú; sin motor de cálculo en el navegador: qué recibe el servidor, en foamboard y en impresora
    p = nueva(1366, 768, YO, "delete window.WebAssembly;window.OUT=[];{const f=window.fetch.bind(window);window.fetch=(i,o)=>{if(o&&o.body)OUT.push([String(i),String(o.body)]);return f(i,o)}};{const s=navigator.sendBeacon.bind(navigator);navigator.sendBeacon=(u,b)=>{if(b&&b.text)b.text().then(t=>OUT.push([u,t]));return true}}")
    try:
        p.goto(U + "workshop#new=trainer&span=1000&make=foamboard"); p.wait(LISTO + "&&document.querySelector('#gal-tengo')", 60); time.sleep(1); p.js("plane.gallery.open({});return 1"); time.sleep(1); p.foto("galeria"); p.click("#gal-tengo"); chk(p.wait(OPEN, 20) and p.js("return !document.querySelector('#gal[open]')"), "la galería lleva a la ventana")
        p.key("Escape"); time.sleep(.6); chk(p.js("return !!document.querySelector('#gal[open]')"), "y al cerrar vuelve a la galería"); p.js("plane.gallery.close();return 1"); chk(p.js("const e=document.querySelector('#f-tengo');return !!e&&e.textContent.length>3"), "está en el menú")
        p.js("tengo.abrir();return 1"); p.wait(OPEN); p.click("[data-a=con][data-v=foamboard]"); p.click("[data-a=con][data-v=print3d]"); time.sleep(.6); p.click("[data-a=ver][data-v=biplane]"); p.js("OUT.length=0;return 1"); p.click(".tg-ficha>.tg-cta"); p.wait("plane.design().assist.mio", 40); time.sleep(9)
        C = [json.loads(b) for u, b in p.js("return OUT") if "/foam" in u]; d = p.js("return plane.design()"); T = [c.get("design", c) for c in C]; D = [x for x in T if "assist" in x]
        chk(C and all(x["assist"]["mio"] == 1 for x in D), f"foamboard: el servidor sólo sabe que lleva equipo propio ({len(C)} peticiones)")
        chk(all(x["mass"].get("battery_g") != d["assist"]["mio"]["b"][2] and x["mass"]["target_g"] == d["mass"]["target_g"] for x in T if "mass" in x), f"pesos: su batería ({d['assist']['mio']['b'][2]} g) no va ({D[0]['mass'].get('battery_g') if D else '?'}); el total ({d['mass']['target_g']} g) sí va, para que el ala aguante")
        crudo = json.dumps(p.js("return OUT")); chk(all(x not in crudo for x in ("X2216", "\"fn\"", "2700", "\"own\"")), "ni motor ni batería en nada de lo que sale"); t = p.js("const r=await fetch('/api/plane/foam',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(plane.design())});const j=await r.json();return [r.status,(j.summary.balance||{}).text]"); chk(t[0] == 200 and "Armarlo" in (t[1] or ""), f"y no dice dónde va la batería: {t[1]}")
        chk(not p.errors, f"consola {p.errors[:3]}")
    finally:
        p.close()

if "c" in WHICH:      # turbina; y nada de nada
    p = nueva(yo={"con": ["print3d"], "motor": {"edf": 64, "s": 4}, "bat": [{"s": 4, "mah": 2200}], "esc": 80})
    try:
        p.goto(U + "workshop#tengo"); p.wait(OPEN + ".querySelector('[data-a=ir]')", 40); p.click("[data-a=ir]"); p.click("[data-a=ver][data-v=jet_edf]"); p.click(".tg-ficha>.tg-cta"); chk(p.wait(LISTO + "&&plane.design().assist.mio", 60), "reactor con su turbina"); chk(p.js("return plane.design().engines.edf_d") == 64, "el cuerpo, para la turbina de 64")
        p.js("tengo.abrir();return 1"); p.wait(OPEN); p.click("[data-a=wipe]"); time.sleep(.3); p.click("[data-a=ir]"); time.sleep(.3); p.todos(); k = p.js("return document.querySelectorAll('.tg-grid button').length"); chk(k >= 30, f"sin apuntar nada salen todos los que caben ({k})"); p.foto("nada")
        chk(not p.errors, f"consola {p.errors[:3]}")
    finally:
        p.close()

if "d" in WHICH:      # cada pantalla en los tamaños que importan y los dos idiomas: nada se sale, todo se puede tocar, todo tiene nombre
    for lang, w, h in (("es", 390, 844), ("en", 390, 844), ("es", 360, 640), ("en", 360, 640), ("es", 1366, 768), ("en", 1024, 700)):
        p = nueva(w, h, YO, lang=lang); q = f"{lang} {w}×{h}"
        try:
            p.goto(U + "workshop#tengo"); p.wait(OPEN, 40); time.sleep(.6); mal, sin = [], []

            def mira(nom):
                time.sleep(.12); mal.extend(f"{nom}: {x}" for x in p.js(MEDIDAS)); sin.extend(f"{nom}: {x}" for x in nombres(p)["sin"]); p.foto(f"{nom}_{lang}_{w}")
            p.js("document.querySelector('[data-a=con][data-v=balsa]').click();return 1"); mira("pon")
            for k in ("motor", "bat", "hel", "esc", "servo"):
                p.js(f"document.querySelector('.tg-slot[data-v={k}]').click();return 1"); mira(k)
                if k == "motor":
                    p.js("document.querySelector('[data-a=otraT]').click();return 1"); mira("motor-otro"); p.js("document.querySelector('[data-a=tipo][data-v=\"1\"]').click();return 1"); mira("turbina"); p.js("document.querySelector('[data-a=tipo][data-v=\"0\"]').click();document.querySelector('[data-a=talla][data-v=\"2212\"]').click();document.querySelector('[data-a=kv][data-v=\"1000\"]').click();return 1")
                p.js("document.querySelector('.tg-hoja .tg-ok').click();return 1")
            if w < 900:
                p.js("document.querySelector('[data-a=ir]').click();return 1")
            time.sleep(.5); mira("aviones"); p.js("document.querySelector('.tg-gr [data-v=no]')?.click();return 1"); mira("no"); p.todos(); mira("todos"); p.js("(document.querySelector('.adapta [data-a=ver]')||document.querySelector('[data-a=ver]')).click();return 1"); mira("ficha"); p.js("const b=document.querySelector('.tg-cam [data-a=cambia]');if(b)b.click();return 1"); mira("ficha-sin")
            chk(not mal, f"{q}: medidas {mal[:6]}"); chk(not sin, f"{q}: todo tiene nombre {sin[:6]}"); chk(not p.errors, f"{q}: consola {p.errors[:2]}")
        finally:
            p.close()

if "e" in WHICH:      # sólo teclado y lector
    p = nueva(1366, 768, {"con": ["print3d"]})
    try:
        p.goto(U + "workshop#tengo"); p.wait(OPEN, 40); time.sleep(.4); chk(foco(p)[1] == "tg-h", "al abrir, el foco está en el título")
        L = []
        for _ in range(16):
            p.key("Tab"); L.append(foco(p))
        chk(L[0][1] == "x" and L[1][1] == "con" and any(x[1] == "hoja" and x[2] == "motor" for x in L), f"Tab va en orden: {[x[1] + ':' + x[2] for x in L[:10]]}")
        for _ in range(30):
            if foco(p)[1:3] == ["hoja", "motor"]:
                break
            p.ws.call("Input.dispatchKeyEvent", type="rawKeyDown", key="Tab", code="Tab", modifiers=8, windowsVirtualKeyCode=9); p.ws.call("Input.dispatchKeyEvent", type="keyUp", key="Tab", code="Tab", modifiers=8, windowsVirtualKeyCode=9)
        p.key("Enter", text="\r"); time.sleep(.2); chk(foco(p)[1] == "tipo", "Intro abre «motor» con el foco dentro")
        seen = set()
        for _ in range(24):
            p.key("Tab"); seen.add(p.js("const e=document.activeElement;return e===document.body?'fuera':e.closest('.tg-hoja')?'hoja':'detrás'"))
        chk("detrás" not in seen, f"con la hoja abierta el Tab no llega a lo de detrás {seen}")
        p.js("document.querySelector('[data-a=talla][data-v=\"2212\"]').focus();return 1"); p.key("Enter", text="\r"); time.sleep(.2); chk(foco(p)[1:3] == ["talla", "2212"], "elegir no pierde el foco")
        p.js("document.querySelector('[data-a=otroK]').focus();return 1"); p.key("Enter", text="\r"); time.sleep(.2); chk(foco(p)[1] == "kv", "«Otro» lleva al campo")
        for c in "980":
            p.key(c)
        r = p.rect(".tg-hoja .tg-ok"); p.click_xy(r[0], r[1]); time.sleep(.5); chk(p.js("return !document.querySelector('.tg-hoja')&&JSON.parse(localStorage.getItem('mech3d.tengo')).motor.kv===980"), "escribir y tocar «Listo» a la primera vale"); chk(foco(p)[1:3] == ["hoja", "motor"], "y el foco vuelve a la casilla del motor")
        chk("avi" in p.js("return document.querySelector('.tg-vivo').textContent"), f"se anuncia: «{p.js('return document.querySelector(chr).textContent'.replace('chr', repr('.tg-vivo')))}»")
        p.js("document.querySelector('.tg-grid [data-a=ver]').focus();return 1"); p.key("Enter", text="\r"); time.sleep(.3); chk(foco(p)[1] == "tg-fn", "un avión: el foco va a su nombre"); p.key("Tab"); f = foco(p); o = p.js("const e=document.activeElement;return [e.getAttribute('aria-valuetext'),document.querySelector('#tengo output').textContent]"); p.key("ArrowLeft"); time.sleep(.2); o2 = p.js("const e=document.activeElement;return [e.getAttribute('aria-valuetext'),document.querySelector('#tengo output').textContent]"); chk(f[1] == "span" and o[0] != o2[0] and o2[0] == o2[1], f"flechas cambian el tamaño y se oye {o[0]} → {o2[0]}")
        p.key("Escape"); time.sleep(.2); chk(foco(p)[1] == "ver" and p.js("return !!document.querySelector('#tengo[open]')"), "Esc cierra sólo el avión y vuelve a su tarjeta"); p.key("Escape"); time.sleep(.3); chk(p.js("return !document.querySelector('#tengo[open]')"), "otro Esc cierra la ventana")
        p.js("document.querySelector('#gal[open]')&&plane.gallery.close();return 1"); chk(not p.errors, f"consola {p.errors[:3]}")
    finally:
        p.close()

if "f" in WHICH:      # sin sitio para guardar; borrar y deshacer; lo guardado viene roto; quien vuelve
    p = nueva(js="Object.defineProperty(Storage.prototype,'setItem',{value(k){throw new DOMException('lleno','QuotaExceededError')}});", lang="es")
    try:
        p.goto(U + "workshop?lang=es#tengo"); p.wait(OPEN, 40); s = p.js("return document.querySelector('.tg-stay').textContent"); chk("no deja guardar" in s or "won’t save" in s, f"sin sitio: lo dice («{s.strip()}»)")
        p.js("for(const x of ['[data-a=con][data-v=print3d]','.tg-slot[data-v=motor]','[data-a=talla][data-v=\"2216\"]','.tg-ok','.tg-slot[data-v=bat]','[data-a=bat][data-v=\"2200\"]','.tg-ok','[data-a=ir]'])document.querySelector(x).click();return 1"); time.sleep(.5); p.todos(); p.js("document.querySelector('[data-a=ver][data-v=trainer]').click();return 1"); p.click(".tg-ficha>.tg-cta"); chk(p.wait(LISTO + "&&plane.design().assist.mio", 60) and p.js("return plane.design().assist.mio.m[2]") == 1250, "y aun así llega al taller con su motor"); p.js("tengo.abrir({ver:true});return 1"); chk(p.wait(OPEN + ".querySelector('.tg-res')", 10), "y sigue apuntado mientras no cierre la página"); chk(not p.errors, f"consola {p.errors[:3]}")
    finally:
        p.close()
    p = nueva(js="Object.defineProperty(window,'localStorage',{get(){throw new DOMException('no','SecurityError')}});")
    try:
        p.goto(U + "workshop#tengo"); chk(p.wait(OPEN, 25), "con el almacén prohibido del todo, la ventana abre")
    finally:
        p.close()
    p = nueva(yo={"con": "roto", "motor": {"id": "no-existe"}, "bat": [None, {"s": 99, "mah": "x"}], "hel": 7, "esc": "<b>"}, js="try{localStorage.setItem('mech3d.plane.current','{}')}catch(e){}")
    try:
        p.goto(U + "workshop#tengo"); chk(p.wait(OPEN, 40), "lo guardado viene roto: abre igual"); chk(p.js("return document.querySelectorAll('.tg-slot.on').length") == 0, "y no cuenta lo que no entiende")
        p.js("localStorage.setItem('mech3d.tengo'," + json.dumps(json.dumps(YO)) + ");location.hash='';return 1"); p.js("document.querySelector('.tg-top [data-a=x]').click();return 1"); time.sleep(.4); chk(p.js("return !document.querySelector('#gal[open]')&&location.pathname==='/workshop'"), "quien ya tenía un avión y cierra se queda en el taller"); p.js("tengo.abrir();return 1"); p.wait(OPEN); chk(p.js("return document.querySelectorAll('.tg-slot.on').length") == 4, "quien vuelve encuentra lo suyo")
        p.click("[data-a=wipe]"); time.sleep(.2); chk(p.js("return localStorage.getItem('mech3d.tengo')===null&&!document.querySelector('.tg-slot.on')"), "«Empezar de cero» lo borra del navegador"); chk(foco(p)[1] == "undo", "con «Deshacer» a mano"); p.click("[data-a=undo]"); time.sleep(.2); chk(p.js("return document.querySelectorAll('.tg-slot.on').length===4&&!!localStorage.getItem('mech3d.tengo')"), "y vuelve")
    finally:
        p.close()

if "g" in WHICH:      # en el taller: cambiar de tamaño, qué comprar, quitar el equipo
    p = nueva(390, 844, YO)
    try:
        p.goto(U + "workshop#tengo"); p.wait(OPEN, 40); p.click("[data-a=ir]"); p.click("[data-a=ver][data-v=trainer]"); p.click(".tg-ficha>.tg-cta"); p.wait(LISTO + "&&plane.design().assist.mio", 60); time.sleep(1)
        L = p.js("return shop.kit().map(x=>[x.cat,x.name,!!x.mine])"); chk({x[0] for x in L if x[2]} == {"motor", "esc", "batt", "servo"}, f"en «Lista de compra», lo suyo sale marcado: {[x[1] for x in L if x[2]]}")
        p.js("shop.open();return 1"); p.wait("document.querySelector('#shop[open]')"); a = p.js("return [document.querySelector('#shop .sh-ad').textContent.includes('Amazon'),[...document.querySelectorAll('#shop .sh-i a')].every(a=>/paid link|enlace pagado/.test(a.textContent)),document.querySelector('#shop [data-v=motor][data-shop=have]').checked]"); chk(a == [True, True, True], "con el aviso de Amazon y «enlace pagado» en todos"); p.foto("comprar")
        p.js("document.querySelector('#shop [data-v=motor][data-shop=have]').click();return 1"); time.sleep(.3); chk(p.js("return [document.querySelector('#shop [data-v=motor][data-shop=have]').checked,document.querySelector('#shop [data-v=batt][data-shop=have]').checked]") == [False, True], "se le puede quitar la marca al motor"); chk("Tu motor" not in p.js("return document.querySelector('#shop').textContent"), "y entonces sale como algo que comprar: " + str(p.js("return shop.kit().find(x=>x.cat==='motor').name")))
        p.js("document.querySelector('#shop [data-v=motor][data-shop=have]').click();return 1"); time.sleep(.2); chk(p.js("return document.querySelector('#shop [data-v=motor][data-shop=have]').checked"), "y volver a ponérsela"); p.js("document.querySelector('#shop').close();plane.simple.stage(1);return 1"); time.sleep(1.2)
        CH = {"con": ["foamboard"], "motor": {"id": "m1806", "talla": "1806", "kv": 2300}, "bat": [{"s": 2, "mah": 850}], "hel": [[5, 3]], "esc": 20, "servo": "5g"}; p.js("localStorage.setItem('mech3d.tengo'," + json.dumps(json.dumps(CH)) + ");tengo.abrir({ver:true});return 1"); p.wait(OPEN); p.click("[data-a=ver][data-v=trainer]"); p.click(".tg-ficha>.tg-cta"); p.wait("plane.design().assist.mio&&plane.design().assist.mio.m[2]===2300", 40); time.sleep(1); p.js("plane.simple.stage(1);return 1"); time.sleep(1.5)
        A = p.js("return [plane.design().wing.span,plane.design().assist.mio.p]"); chk(p.js("return !document.querySelector('.tg-fila p')"), "recién elegido, sin aviso"); p.js("const e=document.querySelector('#s-span');e.value=e.max;for(const k of ['input','change'])e.dispatchEvent(new Event(k,{bubbles:true}));return 1"); p.settle(1500); chk(p.wait("document.querySelector('.tg-fila p')", 10), f"con un motor pequeño, de {A[0] / 10:.0f} cm al mayor: avisa («{p.js('const e=document.querySelector(`.tg-fila p`);return e&&e.textContent')}»)"); p.foto("aviso")
        p.js("const e=document.querySelector('#s-span');e.value=%d;for(const k of ['input','change'])e.dispatchEvent(new Event(k,{bubbles:true}));return 1" % A[0]); p.settle(1500); chk(p.wait("!document.querySelector('.tg-fila p')", 10), "al volver a su tamaño, se quita"); print("    hélice", A[1], "→", p.js("return plane.design().assist.mio.p"), p.js("return plane.design().assist.mio.m"))
        M = p.js("return plane.design().mass"); p.click(".tg-fila [data-tengo=no]"); p.settle(900); m = p.js("return [plane.design().assist.mio||null,plane.design().mass,!!document.querySelector('.tg-fila')]"); chk(m[0] is None and m[1]["target_g"] != M["target_g"] and not m[2], f"«Quitar» deja el recomendado (peso {M['target_g']} → {m[1]['target_g']} g)"); chk(not p.errors, f"consola {p.errors[:3]}")
    finally:
        p.close()

if "h" in WHICH:      # balsa con cúter, calculada por el servidor: la batería, donde equilibra con SU equipo
    p = nueva(1366, 768, {**YO, "con": ["balsa"], "corte": "cuter"}, "delete window.WebAssembly;")
    try:
        p.goto(U + "workshop#tengo"); p.wait(OPEN, 40); p.click("[data-a=ver][data-v=trainer]"); p.click(".tg-ficha>.tg-cta"); p.wait(LISTO + "&&plane.design().assist.mio", 60); chk(p.wait("plane.method()==='balsa'&&plane.balsa.params().cut==='knife'", 10), "entra en balsa y con cúter"); chk(p.wait("plane.balsa.state().sheets", 50), "salen las planchas"); time.sleep(.5); B = p.js("const b=plane.balance(),d=plane.design();return {M:b.M,x:b.xb,d:b.desde,cg:b.cg,got:b.cgGot,g:b.E.batt.g,mio:d.assist.mio.b[2],lead:b.ballast+b.aft}"); chk(B["g"] == B["mio"] and abs(B["cg"] - B["got"]) < 1.5 and B["d"] > 0, f"batería de {B['g']} g a {B['d']} mm del cortafuegos; centro {B['got']:.1f} de {B['cg']:.1f}; plomo {B['lead']}"); p.js("plane.simple.stage(3);return 1"); time.sleep(.8); p.foto("balsa_armar"); chk(not p.errors, f"consola {p.errors[:3]}")
    finally:
        p.close()
if "i" in WHICH:      # todos los equipos de muestra, en los dos idiomas, abriendo cada avión: ni un hueco ni un «undefined»
    import subprocess
    H = os.path.dirname(os.path.abspath(__file__)); E = json.loads(subprocess.run(["node", "--no-warnings", "--input-type=module", "-e", f"import * as m from '{H}/equipos.mjs';console.log(JSON.stringify(Object.values(m).find(v=>v&&typeof v==='object')))"], capture_output=True, text=True).stdout)
    for lang in ("es", "en"):
        p = nueva(1366, 768, {}, lang=lang)
        try:
            p.goto(U + "workshop#tengo"); p.wait(LISTO, 60); mal, av, tot = [], set(), 0
            for nom, yo in E.items():
                r = p.js(f"document.querySelector('.tg-top [data-a=x]')&&document.querySelector('#tengo[open]')&&document.querySelector('.tg-top [data-a=x]').click();await new Promise(r=>setTimeout(r,60));if(document.querySelector('#gal[open]'))plane.gallery.close();localStorage.setItem('mech3d.tengo',{json.dumps(json.dumps(yo))});tengo.abrir();for(let i=0;i<100&&!document.querySelector('#tengo[open]');i++)await new Promise(r=>setTimeout(r,30));const D=document.querySelector('#tengo'),out=[];for(let i=0;i<9;i++){{const m=D.querySelector('.tg-lis [data-a=mas][aria-expanded=false]');if(!m)break;m.click()}}out.push(D.innerText);const ids=[...D.querySelectorAll('[data-a=ver]')].map(b=>b.dataset.v),av=[];for(const id of ids){{D.querySelector(`[data-a=ver][data-v=\"${{id}}\"]`).click();const f=D.querySelector('.tg-ficha');out.push(f?f.innerText:'undefined sin ficha '+id);av.push(...[...D.querySelectorAll('.tg-quema')].map(e=>e.innerText));const x=D.querySelector('.tg-x');if(x)x.click()}}return [out.filter(t=>/undefined|NaN|null|\\[object/.test(t)).map(t=>t.slice(0,90)),ids.length,av]")
                tot += r[1]; mal += [f"{nom}: {x}" for x in r[0]]; av |= set(r[2])
            chk(not mal, f"[{lang}] {len(E)} equipos, {tot} aviones abiertos, sin huecos {mal[:4]}"); chk(not p.errors, f"[{lang}] consola {p.errors[:3]}"); print("    avisos:", *sorted(av)[:14], sep="\n      ")
        finally:
            p.close()

if "j" in WHICH:      # las tres personas: el kit 2212 con 3S, el cajón con varios motores, y quien sólo tiene impresora
    p = nueva(yo={"con": ["print3d"], "motor": {"talla": "2212", "kv": 1000}, "bat": [{"s": 3, "mah": 2200}]})
    try:
        p.goto(U + "workshop#tengo"); p.wait(OPEN, 40); time.sleep(.6); p.click("[data-a=ir]"); time.sleep(.6)
        chk(p.js("return !!document.querySelector('.top .tg-lv.l0')"), "kit 2212: el primero es uno fácil"); chk(p.js("const r=document.querySelector('.tg-res .tg-l').getBoundingClientRect();return r.right<=innerWidth"), "«Cambiar» se ve entero")
        p.todos(); T = p.js("return [...document.querySelectorAll('.cambio em:not(.ad)')].map(e=>e.innerText)"); chk(T and all(re.search("otr[oa]|más|LW-PLA|motor", x, re.I) for x in T), f"en «si cambias algo» se ve qué cambia: {T[:4]}")
        p.click("[data-a=ver][data-v=trainer]"); time.sleep(.3); chk(p.js("return document.querySelectorAll('.tg-usa li').length") == 2, "la ficha dice qué usa de lo suyo"); chk(not p.errors, f"consola {p.errors[:3]}")
    finally:
        p.close()
    p = nueva(yo=YO)
    try:
        p.goto(U + "workshop#tengo"); p.wait(OPEN, 40); time.sleep(.6); p.click(".tg-slot[data-v=motor]"); p.click("[data-a=otrom]"); p.click("[data-a=talla][data-v='2212']"); p.click("[data-a=kv][data-v='1000']"); p.click(".tg-ok"); time.sleep(1.2)
        p.click("[data-a=ir]"); time.sleep(.6); M = p.js("return [...new Set([...document.querySelectorAll('.tg-m>i:last-child')].map(e=>e.textContent))]"); chk({"X2216"} <= set(M) <= {"X2216", "A2212", "Impresión 3D"}, f"cada avión dice qué motor lleva {M}")
        E = "const u=performance.getEntriesByType('resource').map(e=>e.name).find(n=>/[\\/.]tengo\\.js/.test(n)),m=await import(u);"; v = p.js(E + "return m.estado().L.find(r=>r.i===1&&r.st==='si'&&r.nm===1).id"); kv = p.js(E + f"return m.estado().L.find(r=>r.id==='{v}').kit.m.kv")
        p.click(f"[data-a=ver][data-v={v}]"); p.click(".tg-ficha>.tg-cta"); chk(p.wait(LISTO + "&&plane.design().assist.mio", 60) and p.js("return plane.design().assist.mio.m[2]") == kv, f"«{v}» llega al taller con el segundo motor ({kv} KV)")
        g = p.js("return JSON.parse(localStorage.getItem('mech3d.tengo'))"); chk(g["motor"]["kv"] == kv and len(g["otros"]) == 1, "y los dos siguen apuntados"); time.sleep(3); chk(p.js("return !document.querySelector('.tg-fila p')"), "sin avisos en el taller")
        p.js("const g=JSON.parse(localStorage.getItem('mech3d.tengo'));const m=g.motor;g.motor=g.otros[0].motor;g.otros[0].motor=m;localStorage.setItem('mech3d.tengo',JSON.stringify(g));plane.simple.stage(1);return 1"); p.js("dispatchEvent(new Event('change'));return 1"); time.sleep(3); chk(p.js("return !document.querySelector('.tg-fila p')"), "ni aunque el primero de la lista sea el otro"); chk(not p.errors, f"consola {p.errors[:3]}")
    finally:
        p.close()
    p = nueva(yo={"con": ["print3d"]})
    try:
        p.goto(U + "workshop#tengo"); p.wait(OPEN, 40); time.sleep(.6); p.click("[data-a=ir]"); time.sleep(.5); chk(p.js("return !!document.querySelector('.top [data-v=trainer]')"), "sólo impresora: destaca el entrenador"); p.click("[data-a=ver][data-v=trainer]"); time.sleep(.2); chk("lista de compra" in p.js("return document.querySelector('.tg-ficha .tg-falta .u-lab').dataset.tip"), "y dice de dónde sale la lista de compra"); chk(not p.errors, f"consola {p.errors[:3]}")
    finally:
        p.close()

if set("kl") & set(WHICH):      # los 38, siempre: tal cual, con cambios, comprando algo y los que no; buscar; cada cambio se quita; el taller da lo que prometía la lista (k: computador y teléfono; l: Avanzado y teléfono pequeño)
    M = "const u=performance.getEntriesByType('resource').map(e=>e.name).find(n=>/[\\/.]tengo\\.js/.test(n)),m=await import(u);"
    FLOJO = {"v": 1, "con": ["print3d"], "motor": {"id": "a2212_1000", "talla": "2212", "kv": 1000}, "bat": [{"s": 3, "mah": 2200}], "esc": 30, "servo": "9g"}
    PESA = "plane.ready()&&plane.balance()&&!plane.balance().wait&&plane.balance().M>0"
    for lang, w, h, full in (*((("es", 1366, 768, False), ("en", 390, 844, False)) if "k" in WHICH else ()), *((("es", 1100, 700, True), ("en", 360, 640, False)) if "l" in WHICH else ())):
        p = nueva(w, h, FLOJO, lang=lang, js="try{sessionStorage.setItem('mech3d.ui.visit','full');localStorage.setItem('mech3d.plane.ui','\"full\"')}catch(e){}" if full else ""); q = f"{lang} {w}×{h}{' avanzado' if full else ''}"
        try:
            p.goto(U + "workshop#tengo"); p.wait(OPEN, 40); time.sleep(.8)
            if w < 900:
                p.click("[data-a=ir]"); time.sleep(.6)
            L = p.js(M + "return m.estado().L.map(r=>({id:r.id,st:r.st,span:r.span,make:r.make,why:r.why||'',n:(r.receta||[]).length,haria:(r.haria||[]).length,par:r.pariente||''}))"); p.foto(f"grupos_{lang}_{w}")
            orden = [["si", "adapta", "cambio", "no"].index(x["st"]) for x in L]; chk(len(L) == 38 and len({x["id"] for x in L}) == 38 and orden == sorted(orden), f"{q}: los 38, en su orden ({[orden.count(i) for i in range(4)]})")
            chk(all(x["n"] for x in L if x["st"] == "adapta") and all(x["haria"] or x["par"] for x in L if x["st"] == "no"), f"{q}: cada adaptado dice sus cambios y cada «no», qué haría falta o su pariente {[x['id'] for x in L if x['st'] == 'no' and not x['haria'] and not x['par']]}")
            v0 = p.js("return document.querySelectorAll('.tg-lis li').length"); p.todos(); v1 = p.js("return [new Set([...document.querySelectorAll('.tg-grid [data-a=ver]')].map(e=>e.dataset.v)).size,document.querySelectorAll('.tg-no li').length]"); chk(v0 < 30 and sum(v1) == 38, f"{q}: a la vista {v0}; desplegados, {v1[0]} + {v1[1]}")
            chk(p.js("return [...document.querySelectorAll('.adapta li')].every(e=>e.querySelector('em.ad')&&e.querySelector('em.ad').innerText.trim().length>3)"), f"{q}: cada adaptado enseña sus cambios: {p.js('return [...document.querySelectorAll(`.adapta em.ad`)].slice(0,4).map(e=>e.innerText.trim())')}")
            p.js("const e=document.querySelector('[data-n=busca]');e.focus();e.value='BIPLANO';e.dispatchEvent(new Event('input',{bubbles:true}));return 1"); b = p.js("return [document.querySelectorAll('.tg-lis .sv').length,document.activeElement.dataset.n]"); chk(2 <= b[0] <= 7 and b[1] == "busca", f"{q}: buscar «biplano» deja {b[0]} y no pierde el foco"); p.js("document.querySelector('[data-a=cat][data-v=\"2\"]').click();return 1"); chk(p.js("return document.querySelectorAll('.tg-lis .sv').length") == 4 and p.js("return document.querySelector('[data-n=busca]').value") == "", f"{q}: «Planeadores», cuatro"); p.js("document.querySelector('[data-a=cat][data-v=\"\"]').click();return 1")
            A = [x for x in L if x["st"] == "adapta"]
            if not chk(A, f"{q}: hay adaptados con este equipo"):
                continue
            x = max(A, key=lambda r: r["n"]); p.click(f"[data-a=ver][data-v={x['id']}]"); time.sleep(.3); p.foto(f"cambios_{lang}_{w}"); F = "const f=m.estado().ficha,r=f.r;return {id:r.id,st:r.st,span:r.span,make:r.make,M:r.cifras&&r.cifras.M,lead:r.cifras&&r.cifras.lead,si:f.si.map(q=>[q.k,q.v,q.a]),n:f.R.length}"; f = p.js(M + F); t = p.js("return document.querySelector('.tg-cam').innerText"); chk(f["n"] == x["n"] and p.js("return document.querySelectorAll('.tg-cam [role=switch][aria-checked=true]').length") == x["n"], f"{q}: {x['id']}: {t.replace(chr(10), ' | ')[:260]}")
            mal = []; pos = p.js("return [...document.querySelectorAll('.tg-cam li button')].map(e=>Math.round(e.getBoundingClientRect().top))")
            for i in range(x["n"]):
                k = f["si"][i][0]; p.click(f"[data-a=cambia][data-v={k}]"); time.sleep(.15); g = p.js(M + F); m = p.js("return [!!document.querySelector('.tg-cam [role=alert]'),document.querySelector('.tg-ficha>.tg-cta').disabled,[...document.querySelectorAll('.tg-cam li button')].map(e=>Math.round(e.getBoundingClientRect().top)),document.activeElement.dataset.v]")
                if len(g["si"]) != x["n"] - 1 or (g["st"] == "no") != m[0] or m[0] != m[1] or m[3] != k:
                    mal.append([k, g["st"], m])
                if w >= 900 and max(abs(a - b) for a, b in zip(pos, m[2])) > 6:
                    mal.append(["se mueve", k, pos, m[2]])
                if i == 0:
                    p.foto(f"sin-uno_{lang}_{w}")
                p.click(f"[data-a=cambia][data-v={k}]"); time.sleep(.1)
            chk(not mal, f"{q}: cada cambio se quita, dice qué pasa y vuelve {mal[:3]}"); g = p.js(M + F); chk(g == f, f"{q}: y al ponerlos todos, lo mismo de antes {'' if g == f else (f, g)}")
            p.click(".tg-ficha>.tg-cta"); chk(p.wait(LISTO + "&&plane.design().assist.mio&&plane.design().assist.mio.r", 60), f"{q}: al taller con sus cambios"); time.sleep(1.5)
            chk(p.wait("document.querySelector('#toasts [data-tengo=des]')", 8), f"{q}: lo dice al abrir: {p.js('return [...document.querySelectorAll(`#toasts .toast`)].map(e=>e.innerText).find(t=>/dapt/.test(t))')}")
            p.wait(PESA, 90)
            D = "const d=plane.design(),B=plane.balance();return {id:d.assist.type,span:d.wing.span,make:plane.method(),M:B.wood?B.M:B.M+B.ballast+B.aft,lead:B.ballast||-B.aft,cabe:B.cabe,gear:(d.gear||{}).kind||'',body:d.fuselage.kind||'classic',r:(d.assist.mio||{}).r||[]}"; d = p.js(D); p.foto(f"taller_cambios_{lang}_{w}")
            chk(d["id"] == f["id"] and abs(d["span"] - f["span"]) < 1 and d["make"] == f["make"] and len(d["r"]) == f["n"], f"{q}: mismo avión y tamaño ({d['span']} mm)"); chk(abs(d["M"] - f["M"]) <= .06 * f["M"] and abs(d["lead"] - f["lead"]) <= .05 * f["M"] and d["cabe"] is not False, f"{q}: peso {f['M']} g → {d['M']:.0f} g ({(d['M'] / f['M'] - 1) * 100:+.1f} %); plomo {f['lead']} → {d['lead']:.0f} g; la batería cabe: {d['cabe']}")
            u = p.js("const h=await plane.simple.link(),u=h.slice(3);const b=Uint8Array.from(atob(u.replace(/^[a-z0-9]\\./,'').replace(/-/g,'+').replace(/_/g,'/')),c=>c.charCodeAt(0));return await new Response(new Blob([b]).stream().pipeThrough(new DecompressionStream('deflate-raw'))).text()"); chk('"mio"' not in u and json.loads(u)["wing"]["span"] == d["span"], f"{q}: el enlace lleva el avión cambiado, sin su equipo")
            if not full:
                p.js("plane.simple.stage(1);return 1")
            else:
                chk(p.wait("document.querySelector('#tg-av summary')&&document.querySelector('#tg-av summary').offsetHeight>=44", 10), f"{q}: en Avanzado, plegado encima de los pasos: {p.js('return (document.querySelector(`#tg-av summary`)||{}).innerText')}"); p.foto(f"plegado_{lang}_{w}"); p.js("document.querySelector('#tg-av').open=true;return 1")
            p.wait("[...document.querySelectorAll('.tg-cb')].some(e=>e.offsetParent)", 10); time.sleep(1.5); V = "[...document.querySelectorAll('.tg-fila')].find(e=>e.offsetParent)"; chk(p.js(f"return {V}.querySelectorAll('[data-tengo=des1]').length") == f["n"], f"{q}: en el taller siguen a la vista"); chk(p.js(f"return !{V}.querySelector('p')"), f"{q}: y sin avisos: {p.js(f'return ({V}.querySelector(`p`)||{{}}).innerText')}"); p.foto(f"fila_{lang}_{w}")
            c = f["si"][-1]; p.js(f"{V}.querySelector('[data-k={c[0]}]').click();return 1"); chk(p.wait(f"plane.design().assist.mio&&(plane.design().assist.mio.r||[]).length==={f['n'] - 1}&&plane.ready()", 20), f"{q}: se deshace sólo «{c[0]}»"); time.sleep(1.2); p.wait(PESA, 60); e = p.js(D); chk([y[0] for y in e["r"]] == [y[0] for y in f["si"][:-1]] and (c[0] == "span" or e["span"] == d["span"]), f"{q}: y los demás se quedan ({d['M']:.0f} → {e['M']:.0f} g; aviso: {p.js(f'return ({V}.querySelector(`p`)||{{}}).innerText')})")
            if f["n"] > 1:
                p.js(f"({V}.querySelector('[data-tengo=des]')||{V}.querySelector('[data-tengo=des1]')).click();return 1"); chk(p.wait("!(plane.design().assist.mio.r||[]).length&&plane.ready()", 20), f"{q}: «Deshacer todos»: tal cual ({p.js('return plane.design().wing.span')} mm)")
            chk(not p.errors and not p.failed, f"{q}: consola {p.errors[:3]} {p.failed[:3]}")
        finally:
            p.close()

print(n, "comprobaciones,", bad, "mal")
sys.exit(bad > 0)
