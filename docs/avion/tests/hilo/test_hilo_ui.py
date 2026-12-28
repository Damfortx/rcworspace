"""«Para hilo caliente» en Chrome sin ventana: el botón, el ZIP de verdad y la guía.   test_hilo_ui.py [URL] [--shots CARPETA] [--zip CARPETA] [parte…]
Partes (cada una sola, menos de un minuto): telefono pc materiales fallos tipos=K/N. Servidor en marcha (python -m app.public, con deploy/paquete)."""
import base64, io, json, os, re, struct, sys, time, zipfile
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE)); sys.dont_write_bytecode = True
from ui_cdp import Page  # noqa: E402
A = sys.argv[1:]; O = {}
for k in ("--shots", "--zip"):
    if k in A: i = A.index(k); O[k] = A[i + 1]; os.makedirs(A[i + 1], exist_ok=True); del A[i:i + 2]
URL = next((a for a in A if a.startswith("http")), "http://127.0.0.1:8280/workshop"); QUE = [a for a in A if not a.startswith("http")] or ["telefono", "pc", "materiales", "fallos"]; mal = n = 0; p = None
ESPIA = "window.__z=null;{const f=URL.createObjectURL.bind(URL);URL.createObjectURL=(b)=>{if(b instanceof Blob&&b.type!=='text/javascript'&&b.size>2000)window.__z=b;return f(b)}}"
VE = "(()=>{const L=[...document.querySelectorAll('.hilo [data-hilo]')].filter(e=>e.getClientRects().length);for(const e of document.querySelectorAll('.hilo-ve'))if(!L.includes(e))e.classList.remove('hilo-ve');if(L[0])L[0].classList.add('hilo-ve');return L.length===1})()"      # el que se ve (el del otro modo sigue en la página, escondido) queda marcado: .hilo-ve


def chk(ok, t, x=""):
    global mal, n
    n += 1; mal += not ok; print(("  bien " if ok else "  MAL  ") + t, "" if ok else str(x)[:400], flush=True); return ok


def abre(w, h, ui, lang):
    global p
    if p: p.close()
    p = Page(URL + "?ui=" + ui, w, h, mobile=w < 900, lang=lang + "'); localStorage.setItem('mech3d.nostats','1'); localStorage.setItem('mech3d.plane.assist.seen','1", ui=None); chk(p.wait("window.hilo&&window.plane&&window.plane.ready()", 60), f"carga {w}×{h} {ui} {lang}"); p.js(ESPIA)


def ir(paso):
    p.js("const P=window.plane;for(const d of document.querySelectorAll('dialog[open]'))d.close();" + ("P.simple.stage(2)" if paso == 2 else f"P.stepId('{paso}');P.rail&&P.rail.step&&P.rail.step()")); return chk(p.wait(VE, 15), f"el botón está en «{paso}»")


def foto(k):
    if "--shots" in O: time.sleep(0.5); p.shot(os.path.join(O["--shots"], k + ".png"))


def bajados(): return p.js("return performance.getEntriesByType('resource').map(r=>r.name.split('/').pop()).filter(x=>/hilo_/.test(x))")


def zip_():
    r = p.js("for(let k=0;k<400&&window.hilo.estado().busy;k++)await new Promise(r=>setTimeout(r,50));const e=window.hilo.estado();if(!window.__z)return [e,null];const b=new Uint8Array(await window.__z.arrayBuffer());let s='';for(let i=0;i<b.length;i+=32768)s+=String.fromCharCode(...b.subarray(i,i+32768));window.__z=null;return [e,btoa(s)]")
    if not chk(r[1] and "error" not in r[0], "baja el ZIP", r[0]): return None, None
    b = base64.b64decode(r[1]); return r[0], zipfile.ZipFile(io.BytesIO(b))


def mira(z, lang, sufijo=""):
    N = z.namelist(); g = "GUIA.html" if lang == "es" else "GUIDE.html"; chk(z.testzip() is None and g in N and N[0] == g, "ZIP entero, con la guía primero", N[:4]); S = [x for x in N if x.endswith(".stl")]; chk(len(S) >= 4, "hay STL", N); todo = "avion_completo.stl" if lang == "es" else "full_airplane.stl"; partes = [x for x in S if x.startswith("partes/" if lang == "es" else "parts/")]; chk(N[1] == todo and len(partes) >= 3 and len(z.read(todo)) - 84 == sum(len(z.read(x)) - 84 for x in partes), "el avión completo, y sus partes suman lo mismo", N[:8])
    for x in S:
        b = z.read(x); k = struct.unpack("<I", b[80:84])[0]
        if len(b) != 84 + 50 * k or k < 20: chk(False, f"{x} mal formado")
    for x in N:
        if x.endswith(".dxf"):
            t = z.read(x).decode(); q = int(re.search(r"\n90\n(\d+)\n", t).group(1))
            if t.count("LWPOLYLINE") != 1 or t.count("\n10\n") != q or not t.endswith("EOF\n") or "NaN" in t: chk(False, f"{x} mal formado")
    h = z.read(g).decode(); t = re.sub(r"<style>.*?</style>|<[^>]+>", " ", h, flags=re.S); chk(f'lang="{lang}"' in h and not re.search(r"undefined|NaN|\[object|null", t), "guía sin huecos", re.findall(r".{30}(?:undefined|NaN|\[object|null).{20}", t)[:2])
    otro = r"\b(raíz|borde|espuma|mm de la|bisagra|derecha|cuerpo)\b" if lang == "en" else r"\b(root|edge|foam|from the|hinge|right|body|spars?)\b"; m = re.findall(otro, t); chk(not m, "guía en un solo idioma", m[:5])
    nums = [int(v) for v in re.findall(r"\d+", " ".join(re.findall(r"<tr><td>([\d · ]+)</td>", h)))]; chk(sorted(nums) == sorted(int(x.split("/")[1][:2]) for x in S if x.startswith("wirepath/")), "la tabla nombra cada pieza una vez", nums)
    if "--zip" in O: open(os.path.join(O["--zip"], f"{lang}{sufijo}.zip"), "wb").write(z.fp.getvalue())
    return h


def sin_salirse(): return p.js("return [document.documentElement.scrollWidth<=innerWidth,[...document.querySelectorAll('.hilo>*')].filter(e=>e.getClientRects().length).map(e=>{const r=e.getBoundingClientRect();return [Math.round(r.left),Math.round(r.right),Math.round(r.height),e.scrollWidth<=e.clientWidth+1,e.innerText]})]")


def recorrido(w, h, ui, lang):
    paso = 2 if ui == "simple" else "print"; k = f"{'tel' if w < 900 else 'pc'}_{ui}_{lang}"; abre(w, h, ui, lang); ir(paso); chk(not bajados(), "sin tocarlo, no se baja nada de la función", bajados())
    a = sin_salirse(); p.rect(".hilo-ve"); chk(a[0] and all(0 <= x[0] and x[1] <= w and x[3] for x in a[1]) and (w > 900 or all(x[2] >= 44 for x in a[1])), "cabe y se puede tocar", a); chk(a[1][0][4].strip() == ("Para hilo caliente" if lang == "es" else "For hot wire"), "texto del botón", a[1])
    L = p.js("const a=document.querySelector('.hilo [data-wirepath]');return [a.href,a.target,a.rel]"); chk(L == ["https://hot-wire-cnc-toolpath-studio.replit.app/app", "_blank", "noopener noreferrer"], "enlace a Wirepath", L); foto(k); time.sleep(0.2)
    (p.js("return "+VE), p.click(".hilo-ve")); e, z = zip_()
    if z: chk(e["nombre"].endswith("hilo_caliente.zip" if lang == "es" else "hot_wire.zip"), "nombre", e); mira(z, lang, "_" + k)
    time.sleep(0.3); foto(k + "_hecho"); chk(bajados() and p.js(f"return !!{VE}"), "se bajó al usarlo y el botón sigue ahí"); chk(not [x for x in p.errors if "hilo" in x.lower()], "sin errores", p.errors[:2])
    q = p.js("return performance.getEntriesByType('resource').filter(r=>/\\/api\\/plane\\/(build|export|foam|balsa)/.test(r.name)).map(r=>r.name)"); print("     peticiones de cálculo:", len(q))


def telefono():
    for lang in ("es", "en"): recorrido(390, 844, "simple", lang)
    recorrido(390, 844, "full", "es"); recorrido(360, 640, "simple", "en")


def pc():
    for lang in ("es", "en"): recorrido(1280, 800, "full", lang)
    recorrido(1280, 800, "simple", "en")


def materiales():
    abre(1280, 800, "full", "es")
    for m, paso in (("foamboard", "foam-plans"), ("balsa", "balsa-files"), ("print3d", "print")):
        p.js(f"window.plane.method('{m}')"); time.sleep(0.8); p.wait("window.plane.ready()", 30); ir(paso); chk(p.js("return document.querySelectorAll('#step-body .hilo').length") == 1, f"uno solo en {m}"); foto("pc_" + m); p.js("window.plane.simple.ui('simple')"); time.sleep(0.4); p.js("window.plane.simple.stage(2)"); chk(p.wait("document.querySelectorAll('#simple .hilo').length===1", 10), f"Simple, {m}"); foto("pc_simple_" + m); p.js("window.plane.simple.ui('full')"); time.sleep(0.4)
    r = p.js("return window.indice.busca('hilo caliente').map(x=>x.id)"); chk(r and r[0] == "hilo", "el buscador lo encuentra", r); p.js("window.indice.ir('hilo')"); chk(p.wait("document.querySelector('.hilo.ind-marca,.hilo .ind-marca')", 10), "y lo señala")
    p.js("window.i18n.set?window.i18n.set('en'):0"); time.sleep(0.5); t = p.js("return document.querySelector('#step-body .hilo [data-hilo]').innerText.trim()"); chk(t == ("For hot wire" if p.js("return window.i18n.lang()") == "en" else "Para hilo caliente"), "cambia de idioma", t)


def fallos():
    abre(390, 844, "simple", "es"); ir(2); p.ws.call("Network.setBlockedURLs", urls=["*hilo_zip*"]); (p.js("return "+VE), p.click(".hilo-ve")); chk(p.wait("window.hilo.estado().error", 60), "sin red: lo dice"); chk(p.js("return [...document.querySelectorAll('#toasts .err')].some(e=>/hilo/.test(e.textContent))&&!window.__z"), "aviso y ningún archivo"); foto("tel_error"); p.ws.call("Network.setBlockedURLs", urls=[])
    abre(390, 844, "simple", "es"); ir(2); r = p.js("const P=window.plane,d=P.design();const real=P.design;P.design=()=>({...d,wing:{...d.wing,root_chord:NaN}});await window.hilo.baja();P.design=real;return [window.hilo.estado(),!!window.__z]"); chk("error" in r[0] and not r[1], "un diseño roto: error y ningún archivo", r); (p.js("return "+VE), p.click(".hilo-ve")); e, z = zip_(); chk(bool(z), "y después vuelve a funcionar")
    r = p.js("const P=window.plane,d=P.design(),real=P.design;P.design=()=>({...d,wing:{...d.wing,airfoil:'no-existe-il'}});await window.hilo.baja();P.design=real;return [window.hilo.estado(),!!window.__z]"); chk("perfil" in str(r[0].get("error")) and not r[1], "un perfil que no llega: error y ningún archivo", r)


def tipos(k, m):
    abre(1280, 800, "full", "es"); T = sorted(f[:-5] for f in os.listdir(os.path.join(HERE, "..", "designs")) if f.endswith(".json"))[k - 1::m]; ir("print")
    for i, t in enumerate(T):
        d = json.load(open(os.path.join(HERE, "..", "designs", t + ".json"), encoding="utf-8"))["designs"]["def"]; lang = ("es", "en")[i % 2]; p.js("window.plane.load(%s)" % json.dumps(d)); time.sleep(0.3); p.wait("window.plane.ready()", 40)
        p.js("const l=window.i18n.lang;window.i18n.lang=()=>'%s';window.__l=l;await window.hilo.baja();window.i18n.lang=l" % lang); print(t, lang); e, z = zip_()
        if z: mira(z, lang, "_" + t)
    chk(not [x for x in p.errors if "hilo" in x.lower()], "sin errores", p.errors[:2])


for q in QUE:
    print("==", q, flush=True); t0 = time.time()
    if q.startswith("tipos"): tipos(*map(int, q.split("=")[1].split("/")))
    else: globals()[q]()
    print(f"   {time.time() - t0:.0f} s")
if p: p.close()
print(f"\n{n - mal} bien, {mal} mal"); sys.exit(1 if mal else 0)
