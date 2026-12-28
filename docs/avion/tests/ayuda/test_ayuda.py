"""La ayuda («/help», «/es/ayuda»): se ve entera, el buscador encuentra y CADA línea lleva a su sitio en el taller.
   python test_ayuda.py http://127.0.0.1:PUERTO [pagina|enlaces|entradas …] [--fotos CARPETA]"""
import base64
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from ui_cdp import Page  # noqa: E402

A = sys.argv[1:]; FOTOS = A.pop(A.index("--fotos") + 1) if "--fotos" in A else None
U, QUE = A[0].rstrip("/"), [a for a in A[1:] if not a.startswith("--")] or ["pagina", "enlaces", "entradas"]
mal, n = [], 0
LISTO = "window.plane&&plane.ready()&&document.documentElement.classList.contains('s-ready')&&!!window.indice"


def chk(ok, t, x=""):
    global n
    n += 1
    if not ok: mal.append(t); print("  MAL", t, str(x)[:400], flush=True)


def foto(p, nom, todo=False):
    if FOTOS: open(f"{FOTOS}/{nom}.png", "wb").write(base64.b64decode(p.ws.call("Page.captureScreenshot", format="png", captureBeyondViewport=todo)["result"]["data"]))


class Suelta(Page):
    """una página que no es el taller"""
    def goto(self, url):
        self.url = url; self.ws.call("Page.navigate", url=url); self.wait("document.readyState==='complete'", 30); time.sleep(.5)


def errores(p, t): p.pump(); e = [x for x in p.errors if "cloudflare" not in x]; chk(not e, t + ": errores", e[:3])


def pagina():
    for lang, ruta in (("en", "/help"), ("es", "/es/ayuda")):
        for nom, w, h, mov in (("pc", 1366, 768, False), ("ancho", 1920, 1000, False), ("tableta", 820, 1100, True), ("tel", 390, 844, True), ("chico", 320, 568, True)):
            t = f"{lang} {nom}"; p = Suelta(U + ruta, w, h, mobile=mov, lang=lang, ui=None)
            try:
                a = p.js("return Math.max(document.documentElement.scrollWidth,innerWidth)"); chk(a <= w, t + ": se sale de lado", a)
                r = p.js("""const V=(e)=>e.getClientRects().length, L=[...document.querySelectorAll('.fila a,#top a,#ir a,.fin a,summary,#q')].filter(V).map(e=>[e.textContent.trim().slice(0,24),e.getBoundingClientRect()]).filter(([,b])=>b.height<43||b.width<30).map(x=>x[0]); return L""")
                chk(not r, t + ": botones pequeños", r)
                chk(p.js("return document.querySelectorAll('section').length===8&&document.querySelectorAll('h1').length===1&&!/\\[\\[|undefined|\\{\\w+\\}/.test(document.body.innerText)"), t + ": contenido")
                p.js("document.querySelectorAll('img').forEach(i=>i.loading='eager');return 1"); chk(p.wait("[...document.images].length===7&&[...document.images].every(i=>i.complete&&(i.naturalWidth===1200||i.naturalWidth===780))", 15), t + ": fotos")
                foto(p, f"{lang}_{nom}")
                if nom in ("pc", "tel"):
                    foto(p, f"{lang}_{nom}_todo", True)
                    q = lambda s: (p.js(f"const q=document.querySelector('#q');q.value={s!r};q.dispatchEvent(new Event('input'));return 1"), p.js("return [[...document.querySelectorAll('.fila,details')].filter(e=>e.getClientRects().length).map(e=>e.querySelector('h3,summary').textContent),document.querySelector('#hay').textContent]"))[1]
                    for s, x in ((("battery", "Battery position"), ("LASER", "Laser cutter"), ("cg", "CG (balance point)"), ("twin fuselage", "Body")) if lang == "en" else (("bateria", "Posición de la batería"), ("Láser", "Cortadora láser"), ("dos fuselajes", "Cuerpo"), ("print", "Impresión 3D"))):
                        r = q(s); chk(x in r[0], f"{t}: buscar «{s}»", r)
                    r = q("zzzz"); chk(not r[0] and "Sug" in r[1], t + ": sin resultados", r); foto(p, f"{lang}_{nom}_nada") if nom == "tel" else 0
                    r = q(""); chk(len(r[0]) > 60 and not r[1], t + ": vuelve todo", len(r[0]))
                errores(p, t)
            finally: p.close()


def enlaces():
    """en un taller abierto, uno tras otro; y tres llegando de fuera, como quien pulsa en la ayuda"""
    p = Suelta(U + "/help", 1366, 768, lang="en", ui=None); IDS = p.js("return [...new Set([...document.querySelectorAll('a[href*=\"#ir=\"]')].map(a=>a.hash.slice(4)))]"); p.close(); chk(len(IDS) > 60, "hay enlaces", len(IDS))
    from concurrent.futures import ThreadPoolExecutor

    def grupo(g):
        nom, w, h, mov, ui, L = g; p = Page(U + "/workshop#new=trainer", w, h, mobile=mov, lang="en", ui=ui)
        try:
            p.wait(LISTO, 60); time.sleep(1)
            p.js("window.__clics=[];HTMLInputElement.prototype.showPicker=()=>{};const c=HTMLElement.prototype.click;HTMLElement.prototype.click=function(){if(this.type==='file'||this.download){window.__clics.push(this.id||this.download||'archivo');return}return c.call(this)};navigator.clipboard.writeText=async()=>{};return 1")
            for k in L:
                r = p.js(f"""for(const d of document.querySelectorAll('dialog[open]'))d.close(); for(const e of document.querySelectorAll('.ind-marca'))e.classList.remove('ind-marca'); let m=null; const abierto=()=>!!document.querySelector('dialog[open],#sh-page:not([hidden]),.menu.open');
location.hash='#ir={k}'; for(let i=0;i<150&&!(m&&m[1]);i++){{await new Promise(r=>setTimeout(r,80)); const e=document.querySelector('.ind-marca'); if(e){{const b=e.getBoundingClientRect();m=[e.id||e.className,b.width>0&&b.bottom>0&&b.top<innerHeight]}} if(i>25&&(abierto()||window.__clics.length||['guardar','copia','deshacer'].includes('{k}')))break}}
return [m,abierto(),window.__clics.splice(0),(document.querySelector('.toast')||{{}}).textContent||'',location.hash]""")
                sin = {"guardar", "copia", "deshacer", "json", "abrir"}      # no abren nada: guardan, bajan o deshacen
                chk((r[0] and r[0][1]) or r[1] or r[2] or k in sin, f"{nom}: #ir={k} no lleva a nada", r)
                chk(r[4] == "", f"{nom}: #ir={k} se queda en la dirección", r[4])
            errores(p, nom)
        finally: p.close()
    M = len(IDS) // 2
    with ThreadPoolExecutor(4) as e: list(e.map(grupo, [("pc simple", 1366, 768, False, "simple", IDS[:M]), ("pc simple 2", 1366, 768, False, "simple", IDS[M:]), ("tel", 390, 844, True, "simple", IDS[:M]), ("tel 2", 390, 844, True, "simple", IDS[M:])]))
    p = Page(U + "/workshop#ir=fuerza", 1366, 768, lang="en", ui=None, ask=True)      # nadie ha entrado nunca: primero la pregunta y después el sitio
    try:
        chk(p.wait("!!document.querySelector('dialog[open] #s-modo-t')", 60), "primera vez: pregunta el modo"); time.sleep(.5); p.js("[...document.querySelectorAll('dialog[open] button')][0].click();return 1")
        chk(p.wait("!!document.querySelector('#fz h2')&&document.querySelector('#fz').getClientRects().length>0", 40), "primera vez: y llega a la fuerza del ala"); chk(not p.js("return !!(window.aviones&&window.aviones.abierta&&window.aviones.abierta())"), "Aviones no se pone encima"); foto(p, "primera_vez"); errores(p, "primera vez")
    finally: p.close()


def entradas():
    """desde dónde se llega: portada, barra del taller e Índice"""
    for lang, ruta, va in (("en", "/", "/help"), ("es", "/es", "/es/ayuda")):
        for w, h, mov in ((1366, 768, False), (390, 844, True)):
            p = Suelta(U + ruta, w, h, mobile=mov, lang=lang, ui=None)
            try: r = p.js(f"return [...document.querySelectorAll('a[href=\"{va}\"]')].filter(a=>a.getClientRects().length).map(a=>[a.textContent,a.getBoundingClientRect().height,document.documentElement.scrollWidth<=innerWidth])"); chk(r and all(x[2] for x in r), f"portada {lang} {w}", r); foto(p, f"portada_{lang}_{w}")
            finally: p.close()
        p = Page(U + "/workshop#new=trainer", 1366, 768, lang=lang, ui="simple")
        try:
            p.wait(LISTO, 60); r = p.js("const a=document.querySelector('#n-ay'),b=a.getBoundingClientRect(),q=document.querySelector('#ind-b').getBoundingClientRect();return [a.getAttribute('href'),a.textContent,b.width>0&&(b.right<=q.left+1||q.right<=b.left+1),q.width]"); chk(r[0] == va and r[2] and r[3] > 30, f"barra {lang}", r); foto(p, f"barra_{lang}")
            r = p.js("return window.indice.busca('help').concat(window.indice.busca('ayuda')).map(x=>x.id)"); chk(r.count("ayuda") == 2, f"índice {lang}", r)
            p.js("window.indice.ir('ayuda');return 1"); chk(p.wait(f"location.pathname==='{va}'", 15), f"el índice abre la ayuda {lang}")
        finally: p.close()


for q in QUE: print(q, flush=True); globals()[q]()
print(f"{n - len(mal)} bien, {len(mal)} mal"); sys.exit(bool(mal))
