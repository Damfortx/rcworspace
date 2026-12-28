"""La prueba entera de «Convertir», en Chrome y con ratón de verdad, contra un servidor público local.
  python recorrido.py <raíz> <url> <carpeta de salida> <modelo…> [--rapido] [--en] [--tel]
Con cada modelo: subirlo → «Convertir» → verlo sobre el modelo → cambiar tamaño, cortes, mandos y grosor → deshacer y rehacer → guardar, recargar y volver a abrir → bajar el ZIP. Deja <modelo>.zip y <modelo>.json,
que revisa revisar_zip.py con otras librerías. Los modelos que empiezan por «no_» no sirven a propósito: tiene que decirlo con sus palabras y no ofrecer el botón. --rapido: sólo subir, convertir y bajar. --tel: lo mismo que --rapido, haciendo de teléfono (390×844, táctil): ahí las piezas se hacen al bajar."""
import base64, json, os, re, signal, sys, time, traceback
A = [a for a in sys.argv[1:] if not a.startswith("--")]; RAIZ, U, OUT, MODELOS = os.path.abspath(A[0]), A[1], os.path.abspath(A[2]), A[3:]; TEL = "--tel" in sys.argv; RAPIDO, LANG = TEL or "--rapido" in sys.argv, "en" if "--en" in sys.argv else "es"
sys.path.insert(0, os.path.join(RAIZ, "docs/avion/tests")); import ui_cdp  # noqa: E402
signal.signal(signal.SIGTERM, lambda *a: sys.exit(143)); os.makedirs(OUT, exist_ok=True); mal = 0
def ok(que, v, x=""):
    global mal; mal += not v; print(("  bien  " if v else "  MAL   ") + que + (f"  [{x}]" if x != "" else ""), flush=True); return v
def st(p, k): return p.js(f"const s = window.planeConvert.state(); return s && s.{k}")
def foto(p, f): open(os.path.join(OUT, f), "wb").write(base64.b64decode(p.ws.call("Page.captureScreenshot", format="png")["result"]["data"]))
def fase(p, L=("done", "fail"), s=200):
    t = time.time(); p.wait(f"{json.dumps(list(L))}.includes(window.planeConvert.state()?.phase)", s); return time.time() - t
def listo(p, que):
    """espera a que el cambio llegue hasta el final y no quede ninguna pieza vieja a la vista"""
    time.sleep(.35); s = fase(p); f, e = st(p, "phase"), st(p, "stage"); ok(que, f == "done" and not e["stale"], f"{s:.1f} s · {f} {st(p, 'err') or ''} · {st(p, 'F')['g']:.0f} g · {st(p, 'F')['vmin']:.1f} km/h"); return dict(st(p, "keys"))
def subir(p, f):
    p.js("window.planeImport.open(); return 1"); p.wait("!!document.querySelector('#imp-file')", 30); r = p.ws.call("DOM.getDocument")["result"]["root"]["nodeId"]; n = p.ws.call("DOM.querySelector", nodeId=r, selector="#imp-file")["result"]["nodeId"]; p.ws.call("DOM.setFileInputFiles", files=[os.path.abspath(f)], nodeId=n)
def abre(p, k): p.js(f"const b = document.querySelector('.cv-bk'); if (b) b.click(); return 1"); time.sleep(.15); toca(p, f"#conv [data-a=edit][data-v={k}]"); time.sleep(.3)
def toca(p, q):
    """al acabar el cálculo llegan las propuestas y la lista baja: si justo se movió, se vuelve a buscar, como haría cualquiera"""
    for i in range(4):
        try: return p.click(q)
        except RuntimeError:
            if i == 3: raise
            time.sleep(.4)
def desliza(p, f, v): return p.js(f"const i = document.querySelector('#conv input[type=range][data-f=\"{f}\"]'); if (!i) return null; const w = {v}; i.value = w; i.dispatchEvent(new Event('input', {{bubbles: true}})); i.dispatchEvent(new Event('change', {{bubbles: true}})); return +i.value")
def pagina(n):
    p = ui_cdp.Page(U + f"/workshop?t={n}", *((390, 844) if TEL else (1280, 800)), lang=LANG, mobile=TEL)
    if TEL: p.ws.call("Emulation.setUserAgentOverride", userAgent="Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/126 Mobile Safari/537.36"); p.goto(U + "/workshop?t=3"); p.errors.clear(); p.failed.clear()
    return p
def limpio(p, que): ok(que + ": consola y red limpias", not p.errors and not p.failed, str((p.errors + p.failed)[:3]) if p.errors or p.failed else "")
def baja(p, destino):
    """baja el ZIP como lo haría cualquiera: con el botón, a una carpeta"""
    d = os.path.join(OUT, "bajadas"); os.makedirs(d, exist_ok=True); [os.remove(os.path.join(d, x)) for x in os.listdir(d)]; p.ws.call("Browser.setDownloadBehavior", behavior="allow", downloadPath=d); p.click(".cv-dl"); t = time.time()
    if TEL: time.sleep(.3); foto(p, os.path.basename(destino) + "_aviso.png"); p.click("[data-a=dlgo]")
    while time.time() - t < (300 if TEL else 90):
        L = [x for x in os.listdir(d) if x.endswith(".zip")]
        if L: break
        time.sleep(.2)
    ok("baja el ZIP", bool(L), f"{time.time() - t:.1f} s · {L}"); open(destino + ".json", "w").write(json.dumps(p.js("const piel = (P) => { const n = P.length / 9, A = new Float64Array(n + 1), out = []; for (let i = 0; i < n; i++) { const o = 9 * i, u = [0, 1, 2].map((j) => P[o + 3 + j] - P[o + j]), v = [0, 1, 2].map((j) => P[o + 6 + j] - P[o + j]); A[i + 1] = A[i] + Math.hypot(u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]); } for (let k = 0, i = 0; k < 6000; k++) { const w = A[n] * (k + 0.5) / 6000; while (A[i + 1] < w) i++; let a = (k * 0.618034) % 1, b = (k * 0.754877) % 1; if (a + b > 1) { a = 1 - a; b = 1 - b; } out.push([0, 1, 2].map((j) => +(P[9 * i + j] + a * (P[9 * i + 3 + j] - P[9 * i + j]) + b * (P[9 * i + 6 + j] - P[9 * i + j])).toFixed(3))); } return out; }; const s = window.planeConvert.state(), L = s.L; return {C: s.c, F: s.F, eq: s.eq, nose: s.nose, tubes: L.tubes, hatch: L.hatch, batt: L.batt, motors: L.motors, servos: L.servos, rods: L.rods, cuts: L.cuts, gone: L.gone, notes: L.notes, skew: L.skew, made: window.planeConvert.made(), piel: piel(window.planeConvert.skin())}"), default=str))
    if L: os.replace(os.path.join(d, L[0]), destino + ".zip")

def no_sirve(f):
    p = pagina(1)
    try:
        subir(p, f); p.wait("/[a-z]/.test(document.querySelector('#imp-say')?.innerText || '') && !window.planeImport.state().measuring || !!document.querySelector('#imp .bad, #imp [role=alert]')", 40); time.sleep(.8); s = p.js("const D = document.querySelector('#imp'), b = D.querySelector('[data-a=convert]'); return {boton: !!(b && b.offsetParent && !b.hidden), dice: ([...D.querySelectorAll('.u-av, [role=alert], .warn, .bad')].map((e) => e.innerText).join(' ') + ' ' + ((D.querySelector('#imp-say') || {}).innerText || '')).replace(/\\s+/g, ' ').trim().slice(0, 260), va: [...D.querySelectorAll('button')].filter((q) => q.offsetParent).map((q) => q.innerText.trim().split('\\n')[0]).filter(Boolean)}"); ok("no ofrece convertir", not s["boton"]); ok("y dice por qué", len(s["dice"]) > 20, s["dice"]); print("  quedan:", s["va"]); foto(p, os.path.basename(f) + ".png"); limpio(p, "no sirve")
    finally: p.close()

def tarde(f):
    """parece un avión, pero al planearlo no se puede: la ventana lo dice, no se queda esperando y deja hacer uno parecido"""
    p = pagina(1)
    try:
        subir(p, f); p.wait("window.planeImport.state().scr === 'A' && !window.planeImport.state().measuring", 60); p.wait("!!document.querySelector('[data-a=convert]:not([hidden])')", 20); time.sleep(.4); p.click("[data-a=convert]"); fase(p, ("done", "fail", "idle"), 60); s = p.js("return document.querySelector('#conv').innerText.replace(/\\s+/g, ' ')"); ok("dice que no y por qué", st(p, "phase") == "fail" and ("grosor" in s or "thickness" in s), s[:300]); ok("no deja bajar", p.js("const b = document.querySelector('.cv-dl'); return !b || b.getAttribute('aria-disabled') === 'true'")); foto(p, os.path.basename(f) + ".png"); limpio(p, "tarde")
    finally: p.close()

def entero(f):
    n = os.path.splitext(os.path.basename(f))[0] + ("_tel" if TEL else ""); d = os.path.join(OUT, n); p = pagina(1)
    try:
        subir(p, f); p.wait("window.planeImport.state().scr === 'A' && !window.planeImport.state().measuring", 60); p.wait("!!document.querySelector('[data-a=convert]:not([hidden])')", 20); time.sleep(.4); foto(p, n + "_1_coloca.png"); t = time.time(); p.click("[data-a=convert]"); fase(p, ("idle", "wait", "make", "done", "fail"), 60); print("  con cortes: %.1f s" % (time.time() - t)); foto(p, n + "_2_cortes.png"); fase(p, ("done", "fail", "idle")); k0 = dict(st(p, "keys")) if TEL else listo(p, "todas las piezas"); print("  todo: %.1f s" % (time.time() - t)); C0 = st(p, "C"); ok("las piezas están donde estaba el modelo", TEL or st(p, "stage")["real"] == len(k0), st(p, "stage")); foto(p, n + "_3_junto.png")
        p.click("[data-a=view][data-v=model]"); time.sleep(.4); e = st(p, "stage"); ok("«Original» enseña su modelo", e["orig"] >= 1 and e["off"] == bool(st(p, "L")["gone"]), e)
        for v in ("model", "apart", "inside", "joint"): p.click(f"[data-a=view][data-v={v}]"); time.sleep(.3); foto(p, f"{n}_4_{v}.png") if v != "joint" else 0
        if not RAPIDO:
            k = cambios(p, n, k0, C0); C = st(p, "C"); time.sleep(1.5); ok("guardado", st(p, "saved") is True); p.goto(U + "/workshop?t=2"); time.sleep(.8); p.errors[:] = [e for e in p.errors if "abort" not in e.lower()]; p.js("window.plane.gallery.open(); return 1"); time.sleep(.6); p.js("document.querySelector('#gal-conv').scrollIntoView({block: 'center'}); return 1"); p.click("#gal-conv"); time.sleep(.5); k2 = listo(p, "recargar y abrir «Tu modelo convertido»: rehace las piezas"); ok("con todo lo elegido", st(p, "C") == C); ok("y las mismas piezas", k2 == k, [q for q in k if k2.get(q) != k[q]][:6])
        baja(p, d); foto(p, n + "_5_final.png"); limpio(p, "todo el recorrido")
    finally: p.close()

def cambios(p, n, k0, C0):
    span = C0["span"]; n0 = st(p, "undo"); abre(p, "size"); desliza(p, "span", round(span * 1.12 / 10) * 10); k1 = listo(p, "tamaño"); ok("cambia el avión entero", len([q for q in k1 if k0.get(q) != k1[q]]) > .8 * len(k1), f"{span} → {st(p, 'c')['span']}")
    abre(p, "cuts"); c = st(p, "L"); movi = None
    for a in ("body", "wing"):
        for i, v in enumerate(c["cuts"][a]):
            lo, hi = c["limits"][a][i]; m = 12 if hi - v >= 12 else -12 if v - lo >= 12 else 0
            if m and p.js(f"return !!document.querySelector('[data-f=\"cuts.{a}.{i}\"]')"): movi = (a, i, v, m); break
        if movi: break
    if movi: a, i, v, m = movi; desliza(p, f"cuts.{a}.{i}", f"Math.round(+i.value + {m})"); k = listo(p, f"corte {a} {i + 1}"); w = st(p, "L")["cuts"][a][i]; ok("el corte va donde se pidió", abs(w - v - m) < 1.1, f"{v:.1f} → {w:.1f}"); ok("y sólo rehace lo de alrededor", len([q for q in k if k1.get(q) != k[q]]) < .7 * len(k), [q for q in k if k1.get(q) != k[q]]); k1 = k
    else: print("  (ningún corte se puede mover 12 mm en este modelo)")
    abre(p, "ctl"); a0 = st(p, "c")["ail"]
    if desliza(p, "ail.to", 80) is not None: desliza(p, "ail.to", 80); k = listo(p, "alerón hasta el 80 %"); q = [x for x in k if k1.get(x) != k[x]]; ok("sólo cambia el ala", all(re.match("wing|horn|lower|upper", x) for x in q), f"{a0['to']} → {st(p, 'c')['ail']['to']} · {q}"); k1 = k
    g0 = st(p, "F")["g"]; abre(p, "wall"); p.click('[data-f="wall"][data-v="1.2"]'); listo(p, "pared de 1,2"); ok("y pesa más", st(p, "F")["g"] > g0 * 1.08, f"{g0:.0f} → {st(p, 'F')['g']:.0f} g"); foto(p, n + "_6_cambiado.png"); k3 = dict(st(p, "keys")); C3 = st(p, "C"); u = st(p, "undo"); t = time.time()
    for _ in range(u - n0): p.js("document.querySelector('[data-a=undo]').click(); return 1"); time.sleep(.12)
    k = listo(p, f"deshacer {u - n0} pasos"); ok("vuelve al de antes", st(p, "C") == C0 and k == k0, "%.1f s · distintas: %s" % (time.time() - t, [q for q in k if k0.get(q) != k[q]][:8]))
    for _ in range(u - n0): p.js("document.querySelector('[data-a=redo]').click(); return 1"); time.sleep(.12)
    k = listo(p, "rehacerlos"); ok("y otra vez el cambiado", st(p, "C") == C3 and k == k3, [q for q in k if k3.get(q) != k[q]][:8]); return k

for f in MODELOS:
    print("==", os.path.basename(f), flush=True); t = time.time()
    try: {"no": no_sirve, "tarde": tarde}.get(os.path.basename(f).split("_")[0], entero)(f)
    except Exception as e: ok("no terminó", False, "".join(traceback.format_exception_only(type(e), e)).strip()[:400] + " · línea " + str(traceback.extract_tb(e.__traceback__)[-1].lineno) + " / " + str([q.lineno for q in traceback.extract_tb(e.__traceback__)][:3]))
    print("  (%.0f s)" % (time.time() - t), flush=True)
print("MAL:", mal); sys.exit(1 if mal else 0)
