"""Alrededores del taller (ui_spec.md, encargo E4) con Chrome sin ventana: descargas dentro de TikTok/Instagram/Reddit (inapp.js), avisos que no tapan botones, galería y visor.
Uso: python3 docs/avion/tests/test_inapp.py [URL] [--shots CARPETA] [prueba…]     (por defecto http://127.0.0.1:8206/avion; no arranca ningún servidor)
Pruebas: deteccion · app · avisos390 avisos360 avisos844 avisos1366 · galeria · guardar · visor
Las descargas llevan un archivo de mentira y casi todo va sin dibujar el 3D, para no cargar el equipo. Las apps de verdad NO se prueban aquí: sólo su «User-Agent»."""
import json
import os
import shutil
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ui_cdp  # noqa: E402

args = sys.argv[1:]
SH = None
if "--shots" in args:
    i = args.index("--shots")
    SH = args[i + 1]
    del args[i:i + 2]
    os.makedirs(SH, exist_ok=True)
URL = next((a for a in args if a.startswith("http")), "http://127.0.0.1:8206/avion")
WHAT = [a for a in args if not a.startswith("http")]
ok = bad = 0

UA = {
    "tiktok": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 musical_ly_35.1.0 BytedanceWebview/d8a21c6 TikTok",
    "instagram": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/21F90 Instagram 334.0.0.0 (iPhone14,5; iOS 17_5)",
    "facebook": "Mozilla/5.0 (Linux; Android 14; SM-S911B; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/125.0 Mobile Safari/537.36 [FB_IAB/FB4A;FBAV/466.0.0.0;]",
    "reddit": "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0 Mobile Safari/537.36 Reddit/2024.20.0",
    "otra": "Mozilla/5.0 (Linux; Android 14; Pixel 8 Build/AP1A; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/125.0 Mobile Safari/537.36",
}
NORMAL = {
    "safari": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1",
    "chrome": "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Mobile Safari/537.36",
    "pc": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36",
}
HOOK = """(() => { for (const k of ['drawElements', 'drawArrays', 'drawElementsInstanced', 'drawArraysInstanced']) WebGL2RenderingContext.prototype[k] = () => {};
  const real = window.fetch.bind(window); performance.setResourceTimingBufferSize(900);
  window.__mod = (n) => window.M3D_I ? M3D_I(`./${n}.js`) : import((performance.getEntriesByType('resource').find((e) => e.name.includes(`/plane/${n}.js`)) || { name: `/static/plane/${n}.js?v=1` }).name);      // (en la web pública viven en /s/<huella>/…)
  window.__ev = []; document.addEventListener('m3d:export', (e) => window.__ev.push(e.detail));
  window.fetch = async (u, i) => { if (!window.__zip || !/\\/api\\/plane\\/export/.test(String((u && u.url) || u))) return real(u, i);
    return window.__zip === 'mal' ? new Response('{"detail":"cosa técnica"}', { status: 422 }) : new Response(new Blob(['PK-de-mentira']), { headers: { 'Content-Disposition': 'attachment; filename="avion.zip"' } }); }; })()"""
# botones visibles que quedan debajo de algún aviso (los nombres con ayuda, .u-lab, no cuentan: son títulos) (los avisos se vuelven transparentes al toque para poder mirar debajo)
COVER = """const box = document.querySelector('#toasts'), T = [...box.children].map((t) => t.getBoundingClientRect()).filter((r) => r.width), st = document.head.appendChild(document.createElement('style'));
  st.textContent = '#toasts,#toasts *{pointer-events:none!important}'; const out = [];
  for (const e of document.querySelectorAll('button,a[href],input,select,textarea,summary,[role=button]')) { if (box.contains(e) || e.matches('.u-lab')) continue; const b = e.getBoundingClientRect(); if (b.width < 2 || b.height < 2) continue;
    for (const t of T) { const x0 = Math.max(b.left, t.left), x1 = Math.min(b.right, t.right), y0 = Math.max(b.top, t.top), y1 = Math.min(b.bottom, t.bottom); if (x1 - x0 < 2 || y1 - y0 < 2) continue;
      const h = document.elementFromPoint((x0 + x1) / 2, (y0 + y1) / 2); if (h && (h === e || e.contains(h))) out.push((e.id || e.dataset.s || e.textContent.trim().slice(0, 24) || e.className) + ''); } }
  st.remove(); return { over: [...new Set(out)], n: T.length, at: T.map((r) => [r.left, r.top, r.right, r.bottom].map(Math.round)), out: T.some((r) => r.top < 0 || r.left < 0 || r.right > innerWidth || r.bottom > innerHeight) };"""


def chk(c, msg):
    global ok, bad
    if c:
        ok += 1
    else:
        bad += 1
        print("  ✗", msg, flush=True)
    return bool(c)


def page(w=390, h=844, lang="en", ua=None, ui="simple", hook=HOOK):
    goto, ui_cdp.Page.goto = ui_cdp.Page.goto, lambda self, u: None
    try:
        p = ui_cdp.Page(URL, w, h, mobile=min(w, h) < 700, lang=lang, ui=ui)
    finally:
        ui_cdp.Page.goto = goto
    if ua:
        p.ws.call("Network.setUserAgentOverride", userAgent=ua)
    if hook:
        p.ws.call("Page.addScriptToEvaluateOnNewDocument", source=hook)
    p.ws.call("Page.addScriptToEvaluateOnNewDocument", source="try { localStorage.setItem('mech3d.plane.assist.seen', '1'); localStorage.setItem('mech3d.nostats', '1'); } catch (e) {}")
    p.goto(URL)
    chk(p.wait("window.plane && window.plane.simple && document.documentElement.classList.contains('s-ready')", 90), "la página no termina de cargar")
    if not p.js("return !!document.querySelector('script[src*=\"inapp.js\"]')"):
        print("  (index.html todavía no carga inapp.js: lo pone la prueba)")
        p.js("await import('/static/plane/inapp.js?v=1')")
    p.settle(600)
    return p


def shot(p, n):
    if SH:
        p.shot(os.path.join(SH, n + ".png"))


def clean(p, what):
    E = [e for e in p.errors if "favicon" not in e and "422" not in e]
    chk(not E, f"{what}: errores de consola {E[:3]}")


def t_deteccion():
    p = page(ua=NORMAL["chrome"])
    try:
        r = p.js(f"const {{ inApp }} = await window.__mod('inapp'), A = {json.dumps(UA)}, N = {json.dumps(NORMAL)}; return [Object.keys(A).filter((k) => !inApp(A[k])), Object.keys(N).filter((k) => inApp(N[k])), !!window.inapp];")
        chk(r == [[], [], False], f"detección: sin ver {r[0]}, de más {r[1]}, activo en Chrome normal: {r[2]}")
        p.js("window.__zip = 'bien'; plane.simple.stage(2)")
        time.sleep(0.5)
        p.js("document.querySelector('#b-export-top').click()")
        chk(p.wait("window.__ev.length", 10) and p.js("return window.__ev") == [{"ok": True, "what": "zip"}], f"en un navegador normal, el aviso m3d:export: {p.js('return window.__ev')}")
        chk(not p.js("return !!document.querySelector('#inapp')"), "sale el aviso en un navegador normal")
        # falla: en Simple, nada técnico; en Avanzado, el mensaje de siempre
        p.js("plane.set('wing.dihedral', 4)")                    # (otro avión: el de antes ya está en la memoria de la página pública)
        p.settle()
        p.js("document.querySelector('#toasts').replaceChildren(); window.__ev = []; window.__zip = 'mal'; document.querySelector('#b-export-top').click()")
        chk(p.wait("window.__ev.length", 10) and p.js("return window.__ev") == [{"ok": False, "what": "zip"}], "si falla, no lo dice m3d:export")
        chk("técnica" not in p.js("return document.querySelector('#toasts').textContent"), "en Simple sale el mensaje técnico")
        p.js("plane.simple.ui('full'); window.__ev = []; document.querySelector('#b-export-top').click()")
        p.wait("window.__ev.length", 10)
        chk("técnica" in p.js("return document.querySelector('#toasts').textContent"), "en Avanzado no sale el mensaje")
        clean(p, "detección")
    finally:
        p.close()


def t_app():
    d = tempfile.mkdtemp(prefix="m3d_dl_")
    p = page(ua=UA["tiktok"])
    try:
        p.ws.call("Browser.setDownloadBehavior", behavior="allow", downloadPath=d)
        p.js("window.__zip = 'bien'; window.__get = 0; window.__copied = ''; document.addEventListener('click', (e) => { if (e.target.closest && e.target.closest('a[download]')) window.__get++; }, true); navigator.clipboard.writeText = async (t) => { window.__copied = t; }; plane.set('wing.dihedral', 6); plane.simple.stage(2)")
        p.settle()
        p.js("document.querySelector('#b-export-top').click()")
        chk(p.wait("document.querySelector('#inapp[open]')", 10), "no sale el aviso dentro de TikTok")
        p.wait("document.querySelector('#inapp [data-i=copy]:not([disabled])')", 10)
        time.sleep(0.4)
        shot(p, "inapp_en")
        r = p.js("return { t: document.querySelector('#inapp').innerText, get: window.__get, ev: window.__ev.length, toast: document.querySelectorAll('#toasts .ok').length, small: [...document.querySelectorAll('#inapp button')].filter((b) => b.getBoundingClientRect().height < 44).length, fit: document.querySelector('#inapp').getBoundingClientRect().bottom <= innerHeight }")
        chk("This app may not save files." in r["t"] and "Copy link" in r["t"] and "Try here anyway" in r["t"], f"textos: {r['t']}")
        chk(r["get"] == 0 and r["ev"] == 0 and r["toast"] == 0, f"se cuenta o se anuncia una descarga que no ocurrió: {r}")
        chk(r["small"] == 0 and r["fit"], f"botones chicos o fuera de la pantalla: {r}")
        chk(not os.listdir(d), "el archivo bajó sin preguntar")
        p.click("#inapp [data-i=copy]")
        chk(p.wait("window.__copied", 5), "no copia")
        u = p.js("return window.__copied")
        chk("&s=2#p=" in u and "lang=en" in u and "ui=simple" in u, f"enlace: {u[:120]}")
        chk("Copied" in p.js("return document.querySelector('#inapp .s').textContent"), "no dice que copió")
        chk(p.js(f"const {{ readHash }} = await window.__mod('share'); return (await readHash(new URL({json.dumps(u)}).hash)).wing.dihedral") == 6, "el enlace no lleva el avión")
        time.sleep(8.5)                                         # (ui.js ya borró su dirección blob:)
        p.click("#inapp [data-i=go]")
        for _ in range(40):
            if any(x.endswith(".zip") for x in os.listdir(d)):
                break
            time.sleep(0.1)
        f = os.path.join(d, "airplane.zip")                      # (i18n.js pone el nombre en inglés)
        chk(os.path.isfile(f) and open(f).read() == "PK-de-mentira", f"«Try here anyway» no baja el archivo: {os.listdir(d)}")
        chk(p.js("return [window.__get, window.__ev]") == [1, [{"ok": True, "what": "zip"}]], f"después de probar aquí: {p.js('return [window.__get, window.__ev]')}")
        # sin permiso para copiar, y en español
        p.click("#inapp [data-i=x]")
        p.wait("!document.querySelector('#inapp')", 5)
        p.js("i18n.set('es'); navigator.clipboard.writeText = async () => { throw new Error('no'); }; document.execCommand = () => false; window.__ev = []; document.querySelector('#b-export-top').click()")
        p.wait("document.querySelector('#inapp [data-i=copy]:not([disabled])')", 10)
        p.click("#inapp [data-i=copy]")
        time.sleep(0.4)
        shot(p, "inapp_es")
        r = p.js("const i = document.querySelector('#inapp input'); return [i.hidden, i.value.includes('#p='), document.querySelector('#inapp').innerText]")
        chk(r[0] is False and r[1] and "Mantén pulsado" in r[2] and "Copiar enlace" in r[2], f"sin permiso para copiar: {r}")
        p.click("#inapp [data-i=x]")
        p.wait("!document.querySelector('#inapp')", 5)
        chk(p.js("return window.__ev.length === 0 && window.inapp.held() === false"), "cerrar cuenta como descarga")
        clean(p, "app")
    finally:
        p.close()
        shutil.rmtree(d, ignore_errors=True)


MSG = ["Descargado Entrenador_ala_alta_100cm.zip. Dentro tienes las piezas y el LEEME.txt con los pasos.", "Enlace copiado. Quien lo abra verá este mismo avión."]


def avisos(w, h):
    p = page(w, h)
    try:
        def look(name):
            p.js(f"const {{ toast }} = await window.__mod('ui'); document.querySelector('#toasts').replaceChildren(); for (const m of {json.dumps(MSG)}) toast(m, 'ok', 60000);")
            time.sleep(0.9)
            r = p.js(COVER)
            shot(p, f"avisos_{w}x{h}_{name}")
            chk(r["n"] >= 1 and not r["over"] and not r["out"], f"{w}×{h} {name}: {r}")
            p.js("document.querySelector('#toasts').replaceChildren()")
        for m in ("print3d", "foamboard", "balsa"):
            p.js(f"await plane.simple.act('{m}')")
            p.settle()
            for n in (1, 2, 3) if m == "print3d" else (2, 3):
                p.js(f"plane.simple.stage({n})")
                time.sleep(0.4)
                look(f"{m}_{n}")
        p.js("await plane.simple.act('foamboard'); plane.simple.stage(2); await plane.simple.act('trace')")
        p.wait("document.body.classList.contains('trace-on')", 20)
        time.sleep(1.5)
        look("trazar")
        p.js("plane.trace.close(); await new Promise((r) => setTimeout(r, 1200)); await plane.fold.open()")
        chk(p.wait("document.body.classList.contains('fold-on') && !plane.fold.state().loading", 40) and not p.js("return plane.fold.state().error"), f"armar no abre: {p.js('return plane.fold.state().error')}")
        time.sleep(1.5)
        look("armar")
        p.js("plane.fold.close(); await new Promise((r) => setTimeout(r, 1200)); await plane.simple.act('servos')")
        p.wait("document.body.classList.contains('radio-on')", 20)
        time.sleep(1.5)
        look("servos")
        p.js("plane.radio.close(); plane.simple.ui('full')")
        time.sleep(1)
        look("avanzado")
        clean(p, f"avisos {w}×{h}")
    finally:
        p.close()


def t_galeria():
    p = page(lang="en")
    try:
        p.js("plane.gallery.open({ cat: 'raros' })")
        p.wait("!plane.gallery.busy()", 30)
        time.sleep(0.5)
        shot(p, "galeria_en")
        r = p.js("return { on: document.querySelector('.gcats .on').dataset.cat, n: document.querySelectorAll('.gc').length, num: [...document.querySelectorAll('.gnum')].map((e) => e.textContent), lv: [...document.querySelectorAll('.gc .glv')].map((e) => e.innerText.trim()) }")
        chk(r["on"] == "todos" and r["n"] == 38, f"abre en {r['on']} con {r['n']}")
        chk(all(" cm (" in x and " in)" in x and "mm" not in x for x in r["num"]), f"medidas: {r['num'][:4]}")
        chk(set(r["lv"]) <= {"Easy", "Medium", "Demanding", "Expert"}, f"niveles: {set(r['lv'])}")
        for k in ("trainer", "easy_pusher", "delta_prop", "fw_zagi", "delta_edf"):
            p.js(f"document.querySelector('.gc[data-id={k}]').click()")
            time.sleep(0.4)
            c, t = p.js(f"return [i18n.t(document.querySelector('.gc[data-id={k}] .gn').dataset.tip || ''), document.querySelector('.gdbody').innerText]")
            low = (c + " " + t).lower()
            chk(len(c) > 15, f"{k}: el nombre lleva su ayuda: {c}")
            chk(not any(x in low for x in ("straighten", "takes anything", "tough", "takes knocks", "takes hits", "break", "endereza", "aguanta", "resistente", "crash")), f"{k}: promete: {t}")
            chk(k not in ("delta_prop", "delta_edf") or p.js("return !!document.querySelector('.gdbody .glw .ic')"), f"{k}: sin aviso de nivel")
        p.js("i18n.set('es')")
        time.sleep(1)
        chk(p.js("return document.querySelector('.gc[data-id=trainer] .gnum').innerText.trim() === '100 cm'"), "en español, sólo centímetros")
        mis = p.js("i18n.set('en'); await new Promise((r) => setTimeout(r, 800)); return i18n.misses().map((x) => x[0]).filter((x) => /plan|vuela|elevones|hélice|triángulo|estable/i.test(x))")
        chk(not mis, f"sin traducir: {mis}")
        clean(p, "galería")
    finally:
        p.close()


def t_guardar():
    p = page()
    try:
        r = p.js("""const S = () => JSON.parse(localStorage.getItem('mech3d.plane.saved') || '{}'), n = plane.design().name, save = async () => { document.querySelector('#f-save').click(); await new Promise((r) => setTimeout(r, 100)); return S()[n].stage; };
          const out = []; for (const k of [1, 2, 3]) { plane.simple.stage(k); out.push(await save()); }
          plane.simple.ui('full'); plane.stepId('wing'); out.push(await save()); localStorage.removeItem('mech3d.plane.saved'); out.push(await save()); plane.stepId('print'); out.push(await save()); return out;""")
        chk(r == [1, 2, 3, 3, 1, 2], f"paso guardado: {r}")
        clean(p, "guardar")
    finally:
        p.close()


def t_visor():
    """los tipos antiguos: motor y hélice sí; ruedas y cabina que nadie va a encontrar entre las piezas, no"""
    p = page(900, 700, ui="full", hook="")
    try:
        r = p.js("""const out = {}; for (const id of ['trainer', 'stol', 'glider', 'sport']) { plane.chooseType(id, 1000); await new Promise((r) => setTimeout(r, 900));
            const d = plane.design(), G = plane._view.scene.children.filter((g) => g.type === 'Group' && g.children.some((m) => m.geometry && m.geometry.type === 'CylinderGeometry') && !g.children.some((m) => m.geometry && m.geometry.type === 'BoxGeometry'));
            out[id] = G.flatMap((g) => g.children).map((m) => m.geometry.type); } return out;""")
        for k, v in r.items():
            chk("TorusGeometry" not in v and v.count("SphereGeometry") == 5 and v.count("CylinderGeometry") == 2, f"{k}: {v}")
        p.js("plane.chooseType('trainer', 1000); plane.view('iso')")
        p.settle(1500)
        shot(p, "visor_trainer")
        clean(p, "visor")
    finally:
        p.close()


ALL = {"deteccion": t_deteccion, "app": t_app, "avisos390": lambda: avisos(390, 844), "avisos360": lambda: avisos(360, 640), "avisos844": lambda: avisos(844, 390), "avisos1366": lambda: avisos(1366, 768), "galeria": t_galeria, "guardar": t_guardar, "visor": t_visor}
for name in WHAT or ALL:
    print("·", name, flush=True)
    t0 = time.time()
    ALL[name]()
    print(f"  {time.time() - t0:.0f} s", flush=True)
print(f"{ok} bien, {bad} mal")
sys.exit(bool(bad))
