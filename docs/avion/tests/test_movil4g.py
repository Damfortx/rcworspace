"""El simulador con datos móviles: servos ya hechos (sin bajar el motor de 9,8 MB), avión cambiado a mano, cortes de red, 3D del taller quieto, foto del equipo y ahorro de datos.
  python docs/avion/tests/test_movil4g.py [http://127.0.0.1:8231] [carpeta de capturas]        QUE=hecho,iguales,editado,cortes,taller,foto,ahorro,textos
Servidor PÚBLICO (python -m app.public) en marcha y con deploy/ready. iguales: los 38 aviones, con las peticiones que guardó precompute (build/ready-cache del proyecto); PARTE=1/6 lo reparte."""
import glob, json, os, re, subprocess, sys, time, urllib.error, urllib.request
sys.dont_write_bytecode = True
AQUI = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, AQUI)
from ui_cdp import Page
BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8231").rstrip("/"); FOTOS = sys.argv[2] if len(sys.argv) > 2 else None
TODO = "hecho,iguales,editado,cortes,taller,foto,ahorro,textos"; QUE = os.environ.get("QUE", TODO).split(",")
E, LISTO, CAPA = "window.simulador.ui.estado()", "window.simulador&&simulador.ui&&simulador.ui.estado()&&simulador.ui.estado().f==='antes'", "#sim.sm-carga"
mal, n = [], 0
def di(t, bien, x=""):
    global n; n += 1; print(("OK  " if bien else "MAL ") + t, "" if bien and not x else x, flush=True)
    if not bien: mal.append(t)
def con(**k): return "Object.defineProperty(Navigator.prototype,'connection',{configurable:true,get:()=>(%s)});" % json.dumps({"effectiveType": "4g", "saveData": False, **k})
CEL, AHORRO, IPHONE = con(type="cellular"), con(type="cellular", saveData=True), "delete Navigator.prototype.connection;"
UA = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1"
# apunta cada worker que se crea: el motor de Python es uno
ESPIA = "window.__w=[];{const W=Worker;window.Worker=class extends W{constructor(u,o){super(u,o);__w.push(String(u))}}};try{localStorage.setItem('mech3d.nostats','1')}catch(e){}"
class P(Page):
    def goto(self, u): return None
def abre(hash_="#sim", js="", corta=(), lang="es", ua=None, movil=True, ls=None, w=390, h=844, espera=LISTO, t=60, red=False):
    p = P("about:blank", w, h, lang=lang, ui="simple", mobile=movil); src = ESPIA + js + ("try{localStorage.getItem('mech3d.plane.current')||localStorage.setItem('mech3d.plane.current',%s)}catch(e){}" % json.dumps(ls) if ls else "")
    p.ws.call("Page.addScriptToEvaluateOnNewDocument", source=src)
    if ua: p.ws.call("Emulation.setUserAgentOverride", userAgent=ua)
    if red: p.ws.call("Network.emulateNetworkConditions", offline=False, latency=60, downloadThroughput=8e6 / 8, uploadThroughput=2e6 / 8)      # el iPhone no dice qué red tiene: se mide (8 Mb/s)
    if corta: p.ws.call("Network.setBlockedURLs", urls=list(corta))
    p.ws.call("Page.navigate", url=BASE + "/workshop" + hash_); p.bien = p.wait(espera, t) if espera else True
    return p
def foto(p, k):
    if FOTOS: os.makedirs(FOTOS, exist_ok=True); p.shot(os.path.join(FOTOS, k + ".png"))
def entra(p, corta=()):
    """Desde el taller, tocar «Volar», con esos archivos cortados."""
    if corta: p.ws.call("Network.setBlockedURLs", urls=list(corta))
    p.js("simulador.abre();return 1")
def vuelve(p): p.ws.call("Network.setBlockedURLs", urls=[])
TALLER, UI, OTRA = "window.plane&&plane.ready()&&window.simulador", ["*sim_ui.js*"], f"document.querySelector('{CAPA} [data-c=otra]')"
servos = lambda p: p.js("return planeEngine.log.filter(x=>/radio\\/(auto|check)/.test(x.path||''))")
mio = lambda L, q="auto": [x for x in L if q in x["path"]]
_ed = None
def editado():
    """El avión de fábrica con el ala 37 mm más larga: nadie lo tiene hecho."""
    global _ed
    if _ed is None:
        p = abre("", espera="window.plane&&plane.ready()"); _ed = p.js("const d=plane.design();d.wing.span+=37;return JSON.stringify(d)"); p.close()
    return _ed

def hecho():
    p = abre(); L = servos(p); di("avión de fábrica: se puede volar", p.bien); di("los servos salen de lo ya hecho", bool(mio(L)) and all(x["by"] in ("ready", "memory") for x in L), L)
    di("no se arranca el motor de Python", p.js("return __w.length") == 0, p.js("return __w")); di("con sus servos puestos", p.js(f"return !!{E}.u.sv&&{E}.u.sv.solos&&Object.keys({E}.Mo.mandos).length>=3")); di("sin errores", not p.errors, p.errors[:3]); di("nada delante", p.js("return [...document.querySelectorAll('dialog[open]')].map(d=>d.id)") == []); foto(p, "listo_es"); p.close()

def iguales():
    raiz = AQUI; F = []
    while raiz != "/" and not F: raiz = os.path.dirname(raiz); F = glob.glob(os.path.join(raiz, "build/ready-cache/requests-*.json"))
    if not F: print("SALTADA iguales: no está build/ready-cache/requests-*.json"); return
    a, de = map(int, os.environ.get("PARTE", "1/12").split("/")); J = json.load(open(max(F, key=os.path.getmtime)))[0]; L = [(k, r) for k, r in J.items() if "/radio/" in r["path"] and r["query"].get("zones")][a - 1::de]
    v = re.search(r"/s/\w+/", urllib.request.urlopen(BASE + "/workshop").read().decode())[0]; hechas = json.load(urllib.request.urlopen(BASE + v + "ready.json")); C = []
    for k, r in L:
        if k not in hechas: continue
        q = urllib.request.Request(f"{BASE}{r['path']}?kind={r['query']['kind']}", json.dumps(r["body"]).encode(), {"Content-Type": "application/json"})
        for _ in range(8):
            try: sin = json.load(urllib.request.urlopen(q, timeout=100)); break
            except urllib.error.HTTPError as e:
                if e.code not in (429, 503): raise
                time.sleep(4)
        C.append({"id": f"{r['type']} {r['path'][-5:]}", "kind": r["query"]["kind"], "d": r["body"], "sin": sin, "con": json.load(urllib.request.urlopen(BASE + "/r/" + hechas[k]))})
    r0 = next(r for _, r in L); C.append({"id": r0["type"], "kind": "balsa", "d": {**r0["body"], "build": {"method": "balsa"}}, "sin": None, "con": None})
    s = subprocess.run(["node", os.path.join(AQUI, "movil4g_servos.mjs")], input=json.dumps(C), capture_output=True, text=True); O = json.loads(s.stdout) if s.returncode == 0 else []
    di(f"mismo avión con y sin zones: {len(O)} de {len(L) + 1} (parte {a}/{de})", len(O) == len(C) and all(x["datos"] and x["modelo"] and x["revisa"] for x in O), [x for x in O if not (x["datos"] and x["modelo"] and x["revisa"])][:4] or s.stderr[-400:])
    di("se piden con la dirección del taller", all(x["pide"] and x["pide"][0].endswith("&zones=true") for x in O if x["kind"] != "balsa")); di("en balsa no se pide nada", all(not x["pide"] and not x["con"] for x in O if x["kind"] == "balsa"))

def edita():
    ed = editado()
    for k, js, ua in (("red celular", CEL, None), ("3g", con(effectiveType="3g"), None), ("iPhone", IPHONE, UA)):
        p = abre(js=js, ua=ua, ls=ed, red=k == "iPhone"); L = mio(servos(p)); di(f"cambiado a mano, {k}: lo calcula el servidor", p.bien and L and L[-1]["by"] == "server" and L[-1].get("lejos"), L); di(f"  {k}: sin motor de Python", p.js("return __w.length") == 0); di(f"  {k}: con servos", p.js(f"return !!{E}.u.sv")); p.close()
    p = abre(js=IPHONE, ua=UA, ls=ed, espera="window.__w&&__w.length"); di("iPhone con una conexión rápida medida: el navegador", p.bien); p.close()
    p = abre(js=con(), ls=ed, espera="window.__w&&__w.length"); di("conexión normal: lo calcula el navegador, como siempre", p.bien and not any(x["by"] == "server" for x in servos(p)), servos(p)); p.close()
    # el servidor no puede: el navegador
    f = "{const f=window.fetch;window.fetch=(u,o)=>/radio\\/(auto|check)/.test(String(u))?(window.__s=(window.__s||0)+1,Promise.resolve(new Response('{\"detail\":\"x\"}',{status:503}))):f(u,o)}"
    p = abre(js=CEL + f, ls=ed, espera="window.__w&&__w.length"); di("celular y el servidor falla: lo calcula el navegador", p.bien and p.js("return __s") >= 1, servos(p)); p.close()
    p = abre(js=AHORRO + f, ls=ed); di("ahorro de datos y el servidor falla: no se baja el motor y se puede volar", p.bien and p.js("return __w.length") == 0)
    di("  lo dice y deja «Reintentar»", p.js("const f=document.querySelector('[data-fila=servos]');return f.classList.contains('ojo')&&!!f.querySelector('[data-a=reint]')")); p.close()

def cortes():
    ed = editado(); dice = f"document.querySelector('{CAPA} [role=status]')"
    p = abre("", js=CEL, ls=ed, espera=TALLER); entra(p, UI); di("se corta un archivo: lo dice", p.wait(f"{dice}&&/Conexión cortada/.test({dice}.textContent)", 15)); foto(p, "corte")
    vuelve(p); di("  vuelve la señal: sigue solo", p.wait(LISTO, 60)); di("  y la capa de espera se quita", p.js("return document.querySelectorAll('#sim').length") == 1); p.close()
    p = abre("", js=CEL, ls=ed, espera=TALLER); entra(p, UI); di("no vuelve: frase corta y «Reintentar»", p.wait(OTRA, 100), p.js("const c=document.querySelector('#sim');return c&&c.innerText", raise_=False)); foto(p, "sin_conexion")
    span = p.js("return plane.design().wing.span"); di("  el avión sigue siendo el suyo", span == json.loads(ed)["wing"]["span"], span)
    vuelve(p); p.click(CAPA + " [data-c=otra]"); di("  «Reintentar» abre", p.wait(LISTO, 60)); di("  con el mismo avión", p.js(f"return {E}.u.d0.wing.span") == span); p.close()
    # irse antes de que llegue
    p = abre("", js=CEL, ls=ed, espera=TALLER); entra(p, UI); p.wait(f"document.querySelector('{CAPA} [data-c=sal]')", 15); p.click(CAPA + " [data-c=sal]"); time.sleep(.5)
    di("«Volver al taller» mientras baja", p.js("return !document.querySelector('#sim')&&location.hash===''&&!document.documentElement.classList.contains('sim-on')")); di("  y el taller se dibuja", p.js(CUENTA) > 0)
    vuelve(p); entra(p); di("  y se puede volver a entrar", p.wait(LISTO, 60)); p.close()
    # quien llega por #sim la primera vez: la ventana de tamaño no tapa la espera, y sale al volver al taller (con el paquete, lo que se corta al arrancar lo atiende deploy/carga.js)
    p = abre(corta=UI, espera=f"window.M3D_SIM||document.querySelector('{CAPA} [data-c=sal]')")
    if not p.js("return !!document.querySelector('meta[name=mech3d-version]')&&!!window.M3D_CARGA"):
        p.wait("document.querySelector('#s-start')", 20); time.sleep(2); p.click(CAPA + " [data-c=sal]"); time.sleep(.6); di("primera visita por #sim: nada tapa «Volver al taller», y al volver sale la ventana de tamaño", p.js("return !!document.querySelector('#s-start[open]')"))
    p.close()
    # una respuesta ya hecha que se corta una vez no manda a bajar el motor
    f = "{const f=window.fetch;let k=0;window.fetch=(u,o)=>/\\/r\\/|ready\\.json/.test(String(u))&&k++<2?Promise.reject(new TypeError('Failed to fetch')):f(u,o)}"
    p = abre(js=f); di("un corte al pedir lo ya hecho: se repite y no se baja el motor", p.bien and p.js("return __w.length") == 0 and bool(p.js(f"return !!{E}.u.sv")), servos(p)); p.close()

CUENTA = "const R=plane._view.renderer,i=R.info.render.frame;for(let k=0;k<6;k++){plane._view.req();await new Promise(r=>setTimeout(r,80))}return R.info.render.frame-i"
def taller():
    p = abre("#new=trainer", w=1280, h=800, movil=False, espera="window.plane&&plane.ready()"); time.sleep(2); di("en el taller se dibuja", p.js(CUENTA) > 0); a = p.js("const c=plane._view.camera.position.toArray();return c")
    ve = "plane._view.setPropSpin(false);plane._view.renderer.render(plane._view.scene,plane._view.camera);const g=document.createElement('canvas');g.width=320;g.height=200;const x=g.getContext('2d');x.drawImage(plane._view.renderer.domElement,0,0,320,200);const d=x.getImageData(0,0,320,200).data;return Array.from(d)"
    antes = p.js(ve); p.js("simulador.abre();return 1"); di("abre desde el taller", p.wait(LISTO, 60)); di("con el simulador encima, el taller no se dibuja", p.js(CUENTA) == 0)
    p.js("simulador.cierra();return 1"); time.sleep(.5); di("al salir vuelve a dibujarse", p.js(CUENTA) > 0); di("  la cámara no se movió", p.js("return plane._view.camera.position.toArray()") == a); ya = p.js(ve); dif = sum(abs(x - y) > 8 for x, y in zip(antes, ya)); di("  y se ve igual", dif < 200 and len(set(antes)) > 20, f"{dif} de {len(antes)}")
    # falla al abrir: sin WebGL para el campo
    p.js("simulador.ui&&0;window.__g=HTMLCanvasElement.prototype.getContext;return 1"); p.js("simulador.abre();return 1"); p.wait(LISTO, 40); p.js("history.back();return 1"); time.sleep(.6); di("«atrás» sale y se dibuja", p.js(CUENTA) > 0 and p.js("return !simulador.abierto()")); p.close()
    p = abre("", js="window.__r=1;", w=1280, h=800, movil=False, espera="window.plane&&plane.ready()"); p.js("await simulador.abre();simulador.cierra();const u=simulador.ui;const f=plane.balance;plane.balance=()=>{throw new Error('prueba')};await simulador.abre();plane.balance=f;return 1"); di("si falla al preparar: lo dice con «Reintentar»", p.js("return !!document.querySelector('#sim [data-a=reint]')")); p.js("simulador.cierra();return 1"); time.sleep(.3); di("  y al salir el taller se dibuja", p.js(CUENTA) > 0); p.close()

def retrato():
    p = abre("", w=1280, h=800, movil=False, espera="window.plane&&plane.ready()"); p.js("simulador.abre();return 1"); p.wait(LISTO, 60)
    di("la foto del equipo se hace en un rato libre", p.wait(f"!!{E}.u.retrato", 15)); di("  una sola vez", p.js(f"return {E}.u.foto===null"))
    # pedida enseguida, y saliendo a volar enseguida: la misma foto
    h = f"const u={E}.u,c=u.retrato.c,d=c.getContext('2d').getImageData(0,0,c.width,c.height).data;let s=0,n=0;for(let i=0;i<d.length;i++){{s=(s*31+d[i])>>>0;n+=d[i]>0}}return [s,n,c.width,c.height]"; a = p.js(h)
    p.js("simulador.cierra();simulador.abre();return 1"); p.wait(LISTO, 60); di("quien abre el panel antes, la ve", p.js(f"const u={E}.u,sin=!u.retrato;document.querySelector('#sim [data-a=equipo]').click();return sin&&!!u.retrato&&!!document.querySelector('.sq-dib canvas')")); b = p.js(h); di("  y es la misma", a == b and a[1] > 5000, (a, b)); foto(p, "equipo")
    p.js("simulador.cierra();simulador.abre();return 1"); p.wait(LISTO, 60); p.js("document.querySelector('#sim .sm-panel [data-a=volar]').click();return 1"); di("quien vuela antes, ya la lleva hecha", p.js(f"return {E}.f==='vuela'&&!!{E}.u.retrato&&!{E}.u.foto")); di("  la misma", p.js(h) == a); di("sin errores", not p.errors, p.errors[:3]); p.close()

def ahorro():
    p = abre("", js=AHORRO, espera="window.plane&&plane.ready()"); time.sleep(4); R = "return performance.getEntriesByType('resource').map(e=>e.name).filter(u=>/\\/(sim_(ui|escena|modelo|fisica|mando|mando_ui|equipo|peso)|fuerza_calc|tengo_calc|engine_worker)\\.js/.test(u))"
    di("ahorro de datos: el taller no baja el simulador ni el motor", p.js(R) == [] and p.js("return __w.length") == 0, p.js(R)); p.js("planeEngine.warm();return 1"); di("  ni calienta el motor", p.js("return __w.length") == 0)
    p.js("simulador.abre();return 1"); di("  al tocar «Volar», sí", p.wait(LISTO, 60) and p.js("return __w.length") == 0); p.close()

def textos():
    for lang, T in (("es", ("Bajando el simulador…", "Sin conexión. Tu avión sigue en el taller.", "Reintentar", "Volver al taller")), ("en", ("Downloading the simulator…", "No connection. Your airplane is still in the workshop.", "Try again", "Back to the workshop"))):
        v = f"document.querySelector('{CAPA}')"; p = abre("#new=trainer", lang=lang, espera="window.plane&&plane.ready()"); p.ws.call("Network.emulateNetworkConditions", offline=False, latency=100, downloadThroughput=1e6 / 8, uploadThroughput=1e6 / 8); p.js("simulador.abre();return 1")
        di(f"{lang}: dice qué baja", p.wait(f"{v}&&{v}.innerText.includes({json.dumps(T[0])})", 15), p.js(f"return {v}&&{v}.innerText")); foto(p, "baja_" + lang)
        if p.js("return !!window.M3D_SIM"): a = p.js(f"return {v}?parseInt({v}.querySelector('.n').textContent)||0:0"); di(f"{lang}: con el porcentaje de verdad", p.wait(f"!{v}||parseInt({v}.querySelector('.n').textContent||100)>{a}", 30), a)
        p.close(); p = abre("#new=trainer", lang=lang, espera=TALLER); entra(p, UI); p.wait(OTRA, 100); t = p.js(f"return {v}.innerText"); di(f"{lang}: dice qué pasó y qué hacer", all(x in t for x in T[1:]), t); foto(p, "falla_" + lang)
        caja = p.js(f"const c={v};return [...c.querySelectorAll('button')].every(b=>{{const r=b.getBoundingClientRect();return r.height>=30&&r.right<=innerWidth&&r.bottom<=innerHeight&&document.elementFromPoint(r.x+r.width/2,r.y+r.height/2)===b}})"); di(f"{lang}: los botones caben y se tocan", caja); p.close()

F = {"hecho": hecho, "iguales": iguales, "editado": edita, "cortes": cortes, "taller": taller, "foto": retrato, "ahorro": ahorro, "textos": textos}
for q in QUE:
    try: F[q]()
    except Exception as e: di(f"{q}: la prueba se rompió", False, repr(e)[:500])
print(f"{n - len(mal)}/{n}", "" if not mal else "MAL: " + " · ".join(mal)); sys.exit(1 if mal else 0)
