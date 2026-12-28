"""«Fuerza del ala» en Chrome sin ventana. Uso: python3 docs/avion/tests/test_fuerza_ui.py [URL] [--shots CARPETA] [prueba…]
Pruebas (una por llamada, ~1 min): simple avanzado tipos ingles foam balsa vivo demo aire quieto telefono medidas verdad cierre · angulo subir cuentas equipo poner tactil fluido medidas_ang. No arranca ningún servidor."""
import json, os, sys, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from ui_cdp import Page  # noqa: E402
A = sys.argv[1:]; SH = None
if "--shots" in A:
    i = A.index("--shots"); SH = A[i + 1]; del A[i:i + 2]; os.makedirs(SH, exist_ok=True)
URL = next((a for a in A if a.startswith("http")), "http://127.0.0.1:8300/workshop"); WHAT = [a for a in A if not a.startswith("http")] or ["simple"]
ok = bad = 0; p = None


def chk(c, m, x=""):
    global ok, bad
    ok += bool(c); bad += not c
    print(("  ✓ " if c else "  ✗ ") + m + (f"  [{x}]" if x != "" else ""), flush=True); return bool(c)


def shot(n):
    if SH: time.sleep(0.4); p.shot(os.path.join(SH, n + ".png"))


def page(w, h, ui="simple", lang="es", design=None):
    global p
    if p: p.close()
    p = Page(URL + "?ui=" + ui, w, h, mobile=w < 900, lang=lang + "'); localStorage.setItem('mech3d.plane.assist.seen','1", ui=None)      # (como quien ya pasó por la galería de bienvenida)
    chk(p.wait("document.querySelector('[data-fz]') && window.plane && window.plane.load", 60), "la página carga con el botón")
    if design:
        p.js("await window.plane.load(%s)" % json.dumps(design)); time.sleep(0.6); p.wait("window.plane.ready()", 60)


def design(t, q="def"):
    return json.load(open(os.path.join(HERE, "designs", t + ".json")))["designs"][q]


def tap(sel):
    p.wait("document.querySelector(%s)&&document.querySelector(%s).getClientRects().length" % (json.dumps(sel), json.dumps(sel)), 10); r = p.rect(sel)      # (el panel de Simple se escribe un poco después que la página)
    if not chk(r, "se ve " + sel): return
    for k in ("mousePressed", "mouseReleased"): p.ws.call("Input.dispatchMouseEvent", type=k, x=r[0], y=r[1], button="left", clickCount=1)


def st(): return p.js("return window.fuerza.state()")


def opened(t=20):
    c = p.wait("await window.fuerza.state().then((s)=>s&&s.ready)", t); return chk(c, "calcula y se pinta") and st()


def fits(n):
    o = p.js("""const d=document.querySelector('#fz'),b=d.getBoundingClientRect();const L=[...d.querySelectorAll('.fz-panel *,.fz-x,.fz-key *')].filter(e=>{const r=e.getBoundingClientRect();return r.width&&(r.right>b.right+1||r.left<b.left-1)});return [L.length,L.slice(0,3).map(e=>e.outerHTML.slice(0,90)),d.querySelector('.fz-panel').scrollWidth-d.querySelector('.fz-panel').clientWidth]""")
    chk(o[0] == 0 and o[2] <= 0, n + ": nada se sale por los lados", o)


def bajado():
    """archivos de «fuerza» que ha pedido la página"""
    return p.js("return performance.getEntriesByType('resource').map(r=>r.name.split('/').pop().split('?')[0]).filter(n=>/^fuerza/.test(n)).sort()")


def igual(s):
    """el peso y la velocidad mínima son los de la cuenta única y «Datos de vuelo»"""
    w = p.js(r"""const B=window.plane.balance(),t=[...document.querySelectorAll('#stats *')].map(e=>e.textContent).find(x=>/^≈ [0-9]+ km\/h$/.test(x.trim()));return [B&&!B.wait?Math.round((B.M+(B.ballast>.5?B.ballast:0)+(B.aft>.5?B.aft:0))/10)*10:null,t]""")
    chk(s and w[0] and abs(s["kg"] * 1000 - w[0]) < 1, "pesa lo que dice la cuenta única", [s and s["kg"], w[0]])
    if w[1]: chk(s and abs(float(w[1].split()[1]) - s["web"]) <= 0.51, "la velocidad mínima «de Datos de vuelo» es la de Datos de vuelo", [w[1], s and round(s["web"], 1)])


def simple():
    page(390, 844); chk(bajado() == ["fuerza.js"], "sin usarlo sólo baja la entrada", bajado()); shot("simple_enlace"); tap("#simple [data-fz]"); s = opened(); print("   ", s); igual(s); print("    al abrir baja", bajado()); shot("simple_movil"); fits("móvil")
    chk(s and s["via"] == "worker", "calculado en el worker", s and round(s["ms"]))
    p.js("const r=document.querySelector('#fz .fz-rv');r.value=r.min;r.dispatchEvent(new Event('input'));")
    chk(p.wait("document.querySelector('.fz-now').classList.contains('bad')", 5), "muy lento: avisa"); shot("simple_lento")
    p.js("document.querySelectorAll('#fz details').forEach(d=>d.open=true);document.querySelector('.fz-panel').scrollTop=500"); shot("simple_detalles"); fits("detalles")
    p.js("history.back()"); chk(p.wait("!document.querySelector('#fz')", 5), "«Atrás» cierra")
    tap("#simple [data-fz]"); opened(); tap(".fz-x"); chk(p.wait("!document.querySelector('#fz')", 5), "✕ cierra"); time.sleep(0.4)
    chk(p.js("return !(history.state&&history.state.fz) && !!document.activeElement.dataset && 'fz' in document.activeElement.dataset"), "el historial y el foco vuelven a su sitio")


def avanzado():
    page(1280, 720, "full"); p.js("document.querySelector('#inspect-tabs [data-ins=datos]').click()"); time.sleep(0.5); shot("avanzado_boton"); tap("#right [data-fz]"); s = opened(); print("   ", s); igual(s); shot("avanzado"); fits("escritorio")
    p.ws.call("Input.dispatchKeyEvent", type="keyDown", key="Escape", code="Escape", windowsVirtualKeyCode=27); chk(p.wait("!document.querySelector('#fz')", 5), "Esc cierra")


def tipos():
    page(1280, 720)
    for t in (os.environ.get("TIPOS") or "biplane canard tandem triplane delta_prop fw_zagi sailplane_v jet_edf amphibian").split():
        p.js("await window.plane.load(%s)" % json.dumps(design(t))); time.sleep(0.6); p.wait("window.plane.ready()", 60)
        p.js("window.fuerza.open()"); s = opened(); igual(s); print("   ", t, s and [round(s["vs"] * 3.6), s["delta"], [[z["id"], [round(x, 2) for x in z["z"]]] for z in s["zones"]]], p.js("return document.querySelector('.fz-say').innerText")); shot("tipo_" + t)
        p.js("document.querySelector('.fz-x').click()"); time.sleep(0.3)


def ingles():
    page(390, 844, lang="en"); tap("#simple [data-fz]"); opened(); p.js("document.querySelectorAll('#fz details').forEach(d=>d.open=true)"); time.sleep(0.5); shot("ingles")
    print(p.js("return document.querySelector('#fz').innerText")); p.js("document.querySelector('.fz-panel').scrollTop=600"); shot("ingles_2"); fits("inglés")
    import re
    txt = p.js("return document.querySelector('#fz').innerText+' '+[...document.querySelectorAll('#fz [aria-label]')].map(e=>e.getAttribute('aria-label')).join(' ')+' '+document.querySelector('#simple [data-fz]').textContent")
    es = re.findall(r"[^.\n]*(?:[áéíóúñ¿«]|\b(?:ala|fuerza|que|con|peso|punta)\b)[^.\n]*", txt); chk(not es, "en inglés no queda español", es)
    p.js("document.querySelector('.fz-x').click();window.i18n.set('es')"); time.sleep(.6); chk(p.js("return [...document.querySelectorAll('[data-fz]')].every(b=>b.textContent.startsWith('Fuerza del ala'))"), "al cambiar de idioma cambian los botones")


def foam():
    page(844, 390); p.js("window.plane.method('foamboard');return 1"); time.sleep(2); p.wait("window.plane.ready()", 40); p.js("window.fuerza.open()"); s = opened(); print("   ", s["kg"], p.js("return window.plane.balance()?.wait"))
    if chk(p.wait("!window.plane.balance().wait", 60), "llegan los pesos de la espuma"): p.wait("await window.fuerza.state().then((s)=>s&&s.ready)", 10); time.sleep(.5); igual(opened())
    chk("previsto" not in p.js("return document.querySelector('#fz').innerText"), "ya no dice «previsto»"); shot("foam_apaisado"); fits("apaisado")


def balsa():
    page(390, 844); p.js("window.plane.method('balsa');return 1"); p.wait("window.plane.balance()&&!window.plane.balance().wait", 60); p.js("window.fuerza.open()"); s = opened(); print("   ", s); B = p.js("return window.plane.balance()"); chk(abs(s["kg"] * 1000 - B["M"]) <= 5, "pesa lo que dice la balsa", [s["kg"], B["M"]]); shot("balsa_movil"); fits("balsa")


def vel(k): p.js("const r=document.querySelector('#fz .fz-rv'),s=await window.fuerza.state();r.value=s.vs*%f;r.dispatchEvent(new Event('input'))" % k)


def frase(): return p.js("return document.querySelector('.fz-que').innerText.trim()")


def abre(w, h, t="trainer", lang="es", calm=False, cpu=1):
    page(w, h, lang=lang)
    if calm: p.ws.call("Emulation.setEmulatedMedia", features=[{"name": "prefers-reduced-motion", "value": "reduce"}])
    if cpu > 1: p.ws.call("Emulation.setCPUThrottlingRate", rate=cpu)
    otro(t); return st()


def otro(t):
    p.js("const x=document.querySelector('.fz-x');if(x)x.click()"); time.sleep(.4); p.js("await window.plane.load(%s)" % json.dumps(design(t))); time.sleep(.6); p.wait("window.plane.ready()", 60); p.js("window.fuerza.open()"); return opened()


def vivo():
    """la frase y la postura salen de la cuenta y cambian con la velocidad"""
    abre(1366, 768); vistas = []
    for k, clave, trozo in ((2.2, "rapido", "sobra mucha"), (1.4, "comodo", "cómodo"), (1.2, "justo", "justo"), (1.03, "borde", "límite"), (0.96, "centro", "centro del ala"), (0.86, "casi", "casi toda")):
        vel(k); time.sleep(1.9); s = st(); v, q = s["vivo"], s["dibujo"]["pose"]; t = frase(); vistas.append(q["pitch"]); shot("vivo_%s" % clave)
        chk(v["k"] == clave and trozo in t and "aprox." in p.js("return document.querySelector('.fz-sub').innerText"), f"a {k} × la mínima: «{t}»"); chk(abs(q["pitch"] - v["pose"]["pitch"]) < 0.1, "el avión está en esa postura", [round(q["pitch"], 1), round(v["a"], 1)])
    chk(vistas[0] < vistas[1] < vistas[2] < vistas[3] and vistas[5] < 0, "el morro sube al frenar y cae al pasar el límite", [round(x, 1) for x in vistas]); chk(st()["dibujo"]["flecha"], "una flecha dice hacia dónde")
    vel(1.4); time.sleep(1.9); chk(abs(st()["dibujo"]["pose"]["sink"]) < 1e-3 and not st()["dibujo"]["flecha"], "al volver a correr, se recupera")
    r = p.js("return [...document.querySelectorAll('.fz-mkv button')].map(b=>b.innerText)"); chk(r == ["mín", "crucero", "rápida"], "tres marcas", r); p.click(".fz-mkv button:nth-child(3)"); time.sleep(1.2); chk(st()["vivo"]["k"] == "rapido", "tocar una marca lleva la velocidad allí", round(st()["vivo"]["r"], 2))
    otro("jet_edf"); vel(.88); time.sleep(1.9); v = st()["vivo"]; chk(v["k"] == "punta" and st()["dibujo"]["pose"]["roll"] > 15, "si suelta la punta, cae de un ala", frase()); shot("vivo_punta")


def demo():
    """«Frenar hasta caer»: frena hasta que suelta y vuelve"""
    abre(1366, 768); p.click(".fz-demo"); t0, ks = time.time(), []
    while time.time() - t0 < 30:
        s = st()["vivo"]; ks += [s["k"]] if not ks or ks[-1] != s["k"] else []
        if time.time() - t0 > 3 and p.js("return !document.querySelector('.fz-demo').classList.contains('on')"): break
        time.sleep(.1)
    chk(ks == ["comodo", "justo", "borde", "centro", "casi", "centro", "borde", "justo", "comodo"], "pasa por todas las frases y vuelve", [ks, round(time.time() - t0, 1)])
    p.click(".fz-demo"); time.sleep(3.5); p.click(".fz-demo"); v = st()["vivo"]["r"]; time.sleep(.5); chk(st()["vivo"]["r"] == v, "«Parar» la para", round(v, 2))


MALLA = """const u=performance.getEntriesByType('resource').map(r=>r.name).find(n=>/fuerza_ui/.test(n)),V=(await import(u)).vista(),{P,A,NP,L}=V.malla(),s=await window.fuerza.state(),a=s.vivo.viento/57.2958,ca=Math.cos(a),sa=Math.sin(a);
const z=(v)=>P[3*v+2]*ca-P[3*v]*sa;let baja=0,n=0,rev=0,malo=0,sube=0;for(const x of P)if(!Number.isFinite(x))malo++;
L.forEach((l,i)=>{const o=i*NP*2,f=o+(NP-1)*2;let t=0;for(let j=0;j<NP;j++)t=Math.max(t,A[4*(o+2*j)+2]);if(t>0)rev++;if(!l.punta&&l.si===0){baja+=z(o+23*2)-z(f);n++;}});return {baja:baja/n,rev,malo,n:L.length};"""


def aire():
    """el aire: sale de la fuerza, se despega donde suelta, en todos los repartos; y se puede quitar"""
    abre(1366, 768); vel(2.2); time.sleep(1.5); a = p.js(MALLA); vel(1.05); time.sleep(1.5); b = p.js(MALLA); chk(b["baja"] > a["baja"] * 1.8 and a["baja"] > 0, "detrás del ala el aire baja, y más cuanto más ángulo", [round(a["baja"], 1), round(b["baja"], 1)]); chk(a["rev"] == b["rev"] == 0, "pegado mientras el ala aguanta")
    vel(.96); time.sleep(1.5); c = p.js(MALLA); vel(.86); time.sleep(1.5); e = p.js(MALLA); chk(0 < c["rev"] < e["rev"], "se despega donde suelta, y cada vez en más sitio", [c["rev"], e["rev"], e["n"]])
    chk(st()["dibujo"]["anda"], "se mueve"); p.click(".fz-aire"); time.sleep(1.2); q = st()["dibujo"]; chk(not q["aire"] and not q["anda"], "«Aire» lo quita, y sin nada que mover el dibujo descansa", q); p.click(".fz-aire"); time.sleep(.5); chk(st()["dibujo"]["aire"], "y lo pone")
    vistos = "biplane triplane tandem canard fw_zagi twin_body sailplane_t sailplane_v delta_prop".split()
    for t in vistos:
        otro(t); s = []
        for k in (1.4, .88): vel(k); time.sleep(1.1); s.append(p.js(MALLA))
        d = st()["dibujo"]; chk(not s[0]["malo"] and not s[1]["malo"] and s[0]["rev"] == 0 and (s[1]["rev"] > 0) == (t != "delta_prop") and s[0]["baja"] > 0, t, [s[1], d["fps"], frase()])


def quieto():
    """prefers-reduced-motion: nada se mueve solo"""
    abre(1366, 768, calm=True); time.sleep(1); chk(not st()["dibujo"]["anda"], "sin movimiento el bucle está parado"); vel(.9); time.sleep(.8); s = st(); q = s["dibujo"]; chk(q["pose"]["roll"] == 0 and q["pose"]["sink"] == 0 and q["pose"]["pitch"] > 5 and q["flecha"] and not q["anda"], "pasado el límite: quieto y con la flecha", q); shot("quieto")
    p.click(".fz-demo"); vs = set(); t0 = time.time()
    while time.time() - t0 < 17: vs.add(round(st()["vivo"]["r"], 2)); time.sleep(.2)
    chk(len(vs) <= 7, "«Frenar hasta caer» va a saltos, con tiempo para leer", sorted(vs))


def telefono():
    """un teléfono modesto: el procesador, seis veces más lento"""
    s = abre(390, 844, cpu=6); time.sleep(4); q = st()["dibujo"]; chk(q["fps"] >= 30 and q["aire"] and q["lite"], "con el aire puesto, 30 cuadros o más", q); p.js("document.querySelector('.fz-demo').click()"); time.sleep(8); q = st()["dibujo"]; chk(q["fps"] >= 30, "y mientras cambia la velocidad", q)


def medidas():
    """en las cuatro pantallas y los dos idiomas: ni la frase, ni la leyenda, ni la etiqueta se salen; la frase no toca la ✕"""
    for w, h in ((1366, 768), (1100, 700), (390, 844), (360, 640), (844, 390)):
        for lang in ("es", "en"):
            abre(w, h, "jet_edf" if lang == "es" else "biplane", lang)
            for k in (1.4, .9):
                vel(k); time.sleep(1.8); shot(f"m_{w}_{lang}_{k}")
                r = p.js("""const q=(s)=>{const e=document.querySelector(s);return e&&e.getClientRects().length?e.getBoundingClientRect():null},b=q('.fz-3d'),L=['.fz-live','.fz-key','.fz-tag'].map(s=>[s,q(s)]),x=q('.fz-x'),m=[...document.querySelectorAll('.fz-mkv button')].map(e=>{const r=document.createRange();r.selectNodeContents(e);return r.getBoundingClientRect()}),cruza=(a,c)=>a.left<c.right-1&&c.left<a.right-1&&a.top<c.bottom-1&&c.top<a.bottom-1,o=[];
                  for(const [s,r] of L){if(!r){o.push('falta '+s);continue}if(r.left<b.left||r.right>b.right+.5||r.top<b.top||r.bottom>b.bottom+.5)o.push('fuera '+s)}if(cruza(L[0][1],x))o.push('frase y x');if(cruza(L[0][1],L[1][1]))o.push('frase y leyenda');if(cruza(L[1][1],L[2][1]))o.push('etiqueta y leyenda');if(q('.fz-morro')&&q('.fz-morro').width){const M=q('.fz-morro');if(M.left<b.left||M.right>b.right||M.bottom>b.bottom)o.push('fuera morro');if(cruza(M,L[0][1])||cruza(M,L[1][1])||cruza(M,L[2][1]))o.push('morro pisa algo')}if(cruza(m[0],m[1])||cruza(m[1],m[2]))o.push('marcas');const R=q('.fz-rv');if(R.bottom>innerHeight)o.push('la velocidad no se ve');return o""")
                chk(not r, f"{w}×{h} {lang} {k}", r)
            fits(f"{w}×{h} {lang}")


VERDAD = r"""const n=(q)=>performance.getEntriesByType('resource').map(r=>r.name).find(x=>x.includes(q)),U=await import(n('fuerza_ui.js')),C=await import(n('fuerza_calc.js')),S=U.sesion(),m=S.m,B=S.r.B,vs=S.r.vs,R=document.querySelector('#fz .fz-rv'),mal=[],ve=(s)=>document.querySelector(s).innerText.trim();let N=0;
const ok=(c,t)=>{if(!c)mal.push(t)};for(let i=0;i<=24;i++){R.value=+R.min+(R.max-R.min)*i/24;R.dispatchEvent(new Event('input'));await new Promise(r=>setTimeout(r,230));N++;const v=+R.value,r=v/vs,f=C.flight(B,v,m.kg,m.extra),w=S.w,p=U.vista().pintado(),cae=r<.997,L=f.strips.filter(q=>m.surfs[q.si].lift),max=Math.max(...L.filter(q=>q.t<=.97).map(q=>q.u)),t=ve('.fz-que'),id=r.toFixed(2);
ok(/lento/.test(t)===cae,id+' '+t);if(m.delta)ok(!/punta|centro|parte|%/.test(t+ve('.fz-sub')+ve('.fz-now')+ve('.fz-tag')),id+' en delta dice algo que no sabe');else{ok(cae?max>1:max<1.01,id+' máximo '+max.toFixed(2));if(/sobra/.test(t))ok(max<.65,id+' «sobra» al '+max.toFixed(2));if(!cae)ok(ve('.fz-sub').includes(String(Math.round(max*100))),id+' '+ve('.fz-sub'))}
p.alas.forEach((A,si)=>{const Q=f.strips.filter(q=>q.si===si);for(const a of A){if(a[0]<Q[0].t||a[0]>Q[Q.length-1].t)continue;let j=1;while(j<Q.length-1&&a[0]>Q[j].t)j++;const u=Q[j-1].u+(Q[j].u-Q[j-1].u)*(a[0]-Q[j-1].t)/(Q[j].t-Q[j-1].t);ok((a[4]>1)===(cae&&!m.delta&&m.surfs[si].lift&&u>1),id+' rayas en '+si+' '+a[0].toFixed(2))}});
if(p.flechas.every(a=>a.ve)){let s=0;for(const a of p.flechas){let j=0;f.strips.forEach((q,i)=>{if(q.si===a.si)s+=a.h[j++]/p.unit*B.strips[i].dy})}s/=m.kg*9.81;ok(cae?s<1:Math.abs(s-1)<.02,id+' las flechas suman '+s.toFixed(2))}
ok(!cae||!p.morro,id+' cuña al caer');if(!cae)ok(Math.abs(w.pose.pitch-f.a*57.2958)<1e-3,id+' postura')}return [N,[...new Set(mal)].slice(0,8)]"""


def verdad():
    """lo escrito y lo pintado, contra la cuenta rehecha aparte, en toda la barra de velocidad"""
    L = (os.environ.get("TIPOS") or "trainer canard triplane jet_edf fw_glider delta_prop").split(); abre(1100, 700, L[0]); p.ws.s.settimeout(120)
    for i, t in enumerate(L):
        if i: otro(t)
        r = p.js(VERDAD); chk(not r[1], f"{t}: {r[0]} velocidades", r[1] or "")
        vel(1.4); time.sleep(1.3); chk("morro" in p.js("return document.querySelector('.fz-morro').innerText"), "la cuña del morro dice cuánto", p.js("return document.querySelector('.fz-morro').innerText"))
        vel(.88); time.sleep(.5); q = p.js("return document.querySelector('.fz-sub').innerText"); chk(("motor" in q) == (t not in ("fw_glider", "sailplane_t")), "el consejo cuenta con motor sólo si lo tiene", q)


def cierre():
    """al cerrar no queda nada corriendo"""
    page(1100, 700); p.js("""window.__w=[0,0];const O=window.Worker;window.Worker=class extends O{constructor(...a){super(...a);window.__w[0]++}terminate(){super.terminate();window.__w[1]++}};window.__raf=0;const r=window.requestAnimationFrame;window.requestAnimationFrame=(f)=>r((t)=>{if(f.name==='bucle')window.__raf++;f(t)})""")
    otro("trainer"); w0 = p.js("return window.__w"); time.sleep(1); a = p.js("return window.__raf"); chk(a > 10, "abierta: el dibujo anda", a); p.js("document.querySelector('.fz-demo').click()"); time.sleep(2); p.js("document.querySelector('.fz-x').click()"); time.sleep(.3)
    a = p.js("return window.__raf"); time.sleep(1); w = p.js("return window.__w"); chk(p.js("return window.__raf") == a and w[1] == 1 == w0[0] - w0[1], "cerrada a media demostración: ni un cuadro más, y el worker parado", w)
    p.js("window.fuerza.open()"); p.wait("document.querySelector('.fz-x')", 5); p.js("document.querySelector('.fz-x').click()"); time.sleep(.1); p.js("window.fuerza.open()"); opened()


# ------------------------------------------------------------------ «Ángulo de ataque», «Motor, hélice y batería» y «Las cuentas, en vivo»
def ang(a=None):
    p.js("const b=document.querySelector('[data-modo=ang]');if(b.getAttribute('aria-pressed')!=='true')b.click()")
    if a is not None: p.js("const r=document.querySelector('.fz-ra');r.value=%f;r.dispatchEvent(new Event('input'))" % a)


def angulo():
    """la fuerza crece con el ángulo, llega a un máximo y cae; lo dicho, lo pintado y la gráfica van a la par"""
    abre(1366, 768); x = st()["vivo"]["a"]; ang(); time.sleep(.6); s = st(); chk(abs(s["ang"]["a"] - x) < .1 and abs(s["ang"]["peso"] - 1) < .01, "se abre en el ángulo de vuelo recto, aguantando el peso", s["ang"]); m = s["aMax"]; L = []
    for a in (-4, 0, 5, 10, m - 3, m, m + 2, 25): ang(a); time.sleep(.7); s = st(); L.append(s["ang"]["L"])
    chk(all(b > a for a, b in zip(L[:6], L[1:6])) and L[6] < L[5] and L[7] < L[6], f"crece hasta {m:.1f}° y luego cae", [round(v / 9.81 * 1000) for v in L])
    q = p.js("const V=(await import(performance.getEntriesByType('resource').map(r=>r.name).find(n=>/fuerza_ui/.test(n)))).vista().pintado();return [V.alas[0].filter(a=>a[4]>1.03).length,V.alas[0].length]"); chk(q[0] > q[1] * .6, "pasado el máximo, casi toda el ala con rayas", q)
    s = st(); chk(abs(s["dibujo"]["pose"]["pitch"] - 25) < .3 and not s["dibujo"]["flecha"], "el avión está inclinado a ese ángulo", s["dibujo"]["pose"]); t = frase(); chk("Ya no da más" in t and "%.0f" % m in t, t); shot("ang_pasado")
    for a, k in ((m, "No da más: máximo"), (x, "se mantiene"), (0, "cae"), (x + 5, "sube"), (-4.8, "hacia abajo")): ang(a); time.sleep(.5); t = frase(); chk(k in t, f"{a:.1f}°: {t}")
    p.js("const r=document.querySelector('.fz-rv');r.value=r.min;r.dispatchEvent(new Event('input'))"); ang(m); time.sleep(.6); s = st(); print("   ", s["ang"], frase(), p.js("return document.querySelector('.fz-now').textContent"))
    vel(1.4); mal = []
    for a in range(-4, 25, 2):
        ang(a); time.sleep(.35); x, t = st()["x"], p.js("return document.querySelector('.fz-live').innerText"); sube = x["motor"]["sube"]
        if x["L"] > 1.03 * x["W"] and (sube < 0) != ("se frena" in t): mal.append([a, round(sube, 2), t])
    chk(not mal, "si el motor no puede con ese freno, no dice «sube» a secas: la frase y «Lo que sube» van a la par", mal)
    p.click("[data-modo=recto]"); time.sleep(.5); chk(st()["modo"] == "recto" and st()["ang"] is None and not p.js("return document.querySelector('.fz-ra').getClientRects().length"), "«Vuelo recto» vuelve a lo de siempre")
    otro("delta_prop"); ang(14); time.sleep(.6); t = p.js("return document.querySelector('.fz-panel').innerText+frase.textContent".replace("+frase.textContent", "")); chk("máximo desconocido" in t and not p.js("return document.querySelector('.fz-ga .cima')") and "rayas" not in frase(), "delta: sin máximo ni rayas, y lo dice")
    for t in "canard triplane fw_zagi jet_edf sailplane_v biplane".split():
        otro(t); ang(); time.sleep(.3); m = st()["aMax"]; ang(m - 1.5); time.sleep(.5); a = st()["ang"]; ang(m); time.sleep(.5); b = st()["ang"]; ang(m + 3); time.sleep(.5); c = st()["ang"]; chk(a["L"] < b["L"] > c["L"], f"{t}: máximo a {m:.1f}°", [round(z["L"] / 9.81 * 1000) for z in (a, b, c)])


def subir():
    """«Subir al máximo»: lo recorre solo, se para en el máximo y sigue un poco"""
    abre(1366, 768); ang(); time.sleep(.3); p.click(".fz-demo"); L, t0 = [], time.time()
    while time.time() - t0 < 25:
        s = st(); L.append((time.time() - t0, s["ang"]["a"], s["ang"]["tope"]))
        if time.time() - t0 > 2 and p.js("return !document.querySelector('.fz-demo').classList.contains('on')"): break
        time.sleep(.08)
    m = st()["aMax"]; pausa = [x[0] for x in L if abs(x[1] - m) < .05]; chk(pausa and 1.5 < pausa[-1] - pausa[0] < 3.5, "se para en el máximo", round(pausa[-1] - pausa[0], 1) if pausa else L[-3:]); chk(L[-1][1] > m + 3 and L[-1][2] == "pasado", "y sigue un poco más", [round(L[-1][1], 1), round(L[-1][0], 1)])
    abre(1366, 768, calm=True); ang(); time.sleep(.3); p.click(".fz-demo"); vs, t0 = set(), time.time()
    while time.time() - t0 < 13: vs.add(round(st()["ang"]["a"], 1)); time.sleep(.2)
    chk(len(vs) <= 5, "sin movimiento, a saltos", sorted(vs))


def hace(n):
    """la cuenta escrita en la pantalla, hecha a mano"""
    import math, re
    t = n.lstrip("= ").replace("−", "-").replace(",", ".").replace("½", "0.5").replace("·", "*").replace("√", "sqrt").replace("²", "**2").replace("³", "**3")
    assert re.fullmatch(r"[\d.()*/+\-sqrt ]+", t), t
    return eval(t, {"__builtins__": {}, "sqrt": math.sqrt})


def numero(r):
    import re
    return float(re.match(r"−?[\d.,]+", r).group().replace("−", "-").replace(",", "."))


CTAS = """return [...document.querySelectorAll('.fz-c')].map(e=>({k:e.dataset.k,r:e.querySelector('.t b').textContent,n:e.querySelector('.n').textContent,x:e.querySelector('.x').textContent}))"""


def repasa(lang="es"):
    mal, n = [], 0
    for c in p.js(CTAS):
        if not c["n"]: continue
        a, b = hace(c["n"]), numero(c["r"]); a = max(0, a) if c["k"] == "T" else a; n += 1
        if abs(a - b) > max(.012 * abs(b), 6e-5 if c["k"] in ("CDi", "CD") else .006): mal.append([c["k"], c["n"], round(a, 5), c["r"]])
    return n, mal


def cuentas():
    """cada línea, rehecha con sus propios números, da lo que dice; y son los de la pantalla"""
    for t, lang in (("trainer", "es"), ("triplane", "en"), ("jet_edf", "es"), ("fw_zagi", "en"), ("canard", "es"), ("sailplane_t", "es"), ("fw_glider", "es"), ("delta_prop", "en")):
        if t == "trainer" or lang != idioma: abre(1920, 960, t, lang)
        else: otro(t)
        idioma = lang; tot, mal = 0, []
        for k in (.9, 1.0, 1.2, 1.7, 2.6): vel(k); time.sleep(.35); n, m = repasa(); tot += n; mal += m
        x = st(); c = {q["k"]: q for q in p.js(CTAS)}; ang()
        for v in (1.0, 1.6):
            vel(v)
            for a in (-4, 0, 6, 12, 18, 24): ang(a); time.sleep(.3); n, m = repasa(); tot += n; mal += m
        chk(not mal and tot > 80, f"{t}: {tot} cuentas rehechas", mal[:4])
        s = st(); c = {q["k"]: q for q in p.js(CTAS)}; W = round(s["ang"]["L"] / 9.81 * 1000); r = c["L"]["r"]; chk(r.endswith(f"= {W} g") or abs(int(r.split("= ")[1].split()[0]) - W) <= 1, "la fuerza de la cuenta es la de la frase", [r, W])
        x = s["x"]; chk(("LD" in c) == (s["G"] is None) and ("T" in c) == (s["G"] is not None), "con motor o sin motor, las suyas", list(c)); ang(6); vel(1.4); time.sleep(.3); shot("cuentas_" + t)


def equipo():
    """motor, hélice y batería: cambian el peso y todas las cuentas; avisa si quema; se puede volver"""
    abre(1366, 900); s0 = st(); k0 = s0["equipo"]; print("   ", k0, {k: v for k, v in s0["vuela"].items() if k != "curva"}); mio0 = p.js("return JSON.stringify(window.plane.design())")
    sel = lambda c, i: p.js("const s=document.querySelector(%s);s.selectedIndex=%d;s.dispatchEvent(new Event('change'))" % (json.dumps(c), i))
    op = p.js("return [...document.querySelector('.fz-sb').options].map(o=>o.textContent)"); sel(".fz-sb", next(i for i, t in enumerate(op) if t.startswith("3S · 2700"))); time.sleep(.4); s = st(); chk(s["kg"] > s0["kg"] + .05 and s["vs"] > s0["vs"], "más batería: pesa más y la mínima sube", [s0["kg"], s["kg"], round(s0["vs"] * 3.6, 1), round(s["vs"] * 3.6, 1)])
    chk("(+" in p.js("return document.querySelector('.fz-kg').textContent") and str(round(s["kg"] * 1000)) in p.js("return document.querySelector('.fz-kg').textContent"), "y lo dice", p.js("return document.querySelector('.fz-kg').textContent"))
    n, m = repasa(); chk(not m, "las cuentas, con el peso nuevo", m)
    op = p.js("return [...document.querySelector('.fz-sm').options].map(o=>o.textContent)"); sel(".fz-sm", next(i for i, t in enumerate(op) if t.startswith("A2212 · 1000"))); time.sleep(.3); sel(".fz-sh", p.js("return document.querySelector('.fz-sh').options.length") - 1); time.sleep(.4); t = p.js("return document.querySelector('.fz-ojo').textContent"); chk("quema" in t or "límite" in t, "hélice demasiado grande: avisa", t); shot("equipo_quema")
    sel(".fz-sm", len(op) - 1); time.sleep(.2); p.js("const a=document.querySelector('.fz-ta'),b=document.querySelector('.fz-kv');a.value='2216';b.value='1100';b.dispatchEvent(new Event('change'))"); time.sleep(.4); s = st(); chk(s["equipo"]["motor"].get("talla") == "2216" and s["G"]["T0"] > 0, "a mano: 2216 y 1100 KV", [s["equipo"]["motor"], round(s["G"]["T0"], 1), p.js("return document.querySelector('.fz-otro p').textContent")])
    p.js("const b=document.querySelector('.fz-ta');b.value='99';b.dispatchEvent(new Event('change'))"); chk("cuatro números" in p.js("return document.querySelector('.fz-otro p').textContent"), "si no se entiende, dice qué escribir"); shot("equipo_mano")
    p.click(".fz-vuelve"); time.sleep(.4); s = st(); chk(abs(s["kg"] - s0["kg"]) < 1e-6 and abs(s["vs"] - s0["vs"]) < 1e-3 and s["equipo"]["mah"] == k0["mah"], "«Volver al de antes» deja todo igual", [s["kg"], s["vs"]]); chk(p.js("return JSON.stringify(window.plane.design())") == mio0, "mirar otro equipo no toca el avión")
    v = s["vuela"]; vel(1.4); chk(v["vmax"] > v["vmin"] and v["tw"] > 0, "de fábrica: vuela", [round(v["vmax"] * 3.6), round(v["tw"], 2)])
    for t in ("jet_edf", "delta_prop"):                                   # la batería más grande: la frase pasa a dos renglones y la leyenda no la pisa
        otro(t); sel(".fz-sb", p.js("return document.querySelector('.fz-sb').options.length") - 1); time.sleep(1.2); r = p.js("const a=document.querySelector('.fz-live').getBoundingClientRect(),b=document.querySelector('.fz-key').getBoundingClientRect();return a.left<b.right&&b.left<a.right&&a.top<b.bottom&&b.top<a.bottom"); chk(not r, f"{t}: la leyenda no pisa la frase", frase())
    otro("jet_edf"); s = st(); chk(s["equipo"]["motor"].get("edf") and not p.js("return document.querySelector('.fz-sh').getClientRects().length"), "turbina: sin hélice", s["equipo"]["motor"]); sel(".fz-sm", 5); time.sleep(.3); print("   ", st()["equipo"], p.js("return document.querySelector('.fz-eq').innerText.slice(-600)")); shot("equipo_edf")
    otro("fw_zagi"); s0 = st(); op = p.js("return [...document.querySelector('.fz-sb').options].map(o=>o.textContent)"); sel(".fz-sb", max(i for i, t in enumerate(op) if t.startswith("3S"))); time.sleep(.5); s = st(); chk(s["kg"] != s0["kg"], "ala volante: también", [s0["kg"], s["kg"], p.js("return document.querySelector('.fz-kg').textContent")])
    for t in ("sailplane_t", "fw_glider"): otro(t); chk(st()["equipo"] is None and not p.js("return document.querySelector('.fz-eqd')"), f"{t}: sin motor no sale")


def poner():
    """«Ponerlo en mi avión»: el mismo camino que «Lo que ya tengo»"""
    abre(1366, 900); s0 = st(); op = p.js("return [...document.querySelector('.fz-sm').options].map(o=>o.textContent)"); p.js("const s=document.querySelector('.fz-sm');s.selectedIndex=%d;s.dispatchEvent(new Event('change'))" % next(i for i, t in enumerate(op) if t.startswith("SunnySky X2216"))); time.sleep(.3); p.js("const s=document.querySelector('.fz-sb'),i=[...s.options].findIndex(o=>o.textContent.startsWith('3S · 2200'));s.selectedIndex=i;s.dispatchEvent(new Event('change'))"); time.sleep(.3); s = st(); print("   ", s["kg"], s["equipo"]["motor"])
    p.click(".fz-pon"); time.sleep(3); p.wait("await window.fuerza.state().then((s)=>s&&s.ready)", 15); z = st(); m = p.js("return window.plane.design().assist.mio"); chk(m and m["m"][2] == 1250 and m["b"][:2] == [3, 2200], "queda en el avión", m); chk(abs(z["kg"] / s["kg"] - 1) < .08 and z["equipo"]["motor"].get("id") == s["equipo"]["motor"]["id"], "y la pantalla sigue con ese equipo; el taller recoloca ala y cola y el peso cambia algo", [s["kg"], z["kg"]]); igual(z)
    shot("puesto"); p.js("document.querySelector('.fz-x').click()"); time.sleep(.8); chk(p.js("return [...document.querySelectorAll('.tg-fila')].some(e=>e.innerText.includes('Quitar'))"), "sale «Con tu equipo · Quitar»"); shot("puesto_taller"); p.js("document.querySelector('.tg-fila [data-tengo=no]').click()"); time.sleep(1.5); chk(not p.js("return window.plane.design().assist.mio"), "y se quita")
    for t in ("fw_zagi", "jet_edf"):
        otro(t); p.js("const s=document.querySelector('.fz-sb');s.selectedIndex=Math.min(s.options.length-1,s.selectedIndex+1);s.dispatchEvent(new Event('change'))"); time.sleep(.4); s = st(); p.js("document.querySelector('.fz-pon').click()"); time.sleep(3); p.wait("await window.fuerza.state().then((s)=>s&&s.ready)", 15); z = st(); chk(abs(z["kg"] - s["kg"]) < .012 and z["equipo"]["mah"] == s["equipo"]["mah"], f"{t}: puesto, mismo peso", [s["kg"], z["kg"]]); p.js("document.querySelector('.fz-x').click();window.plane.set('assist.mio',null)"); time.sleep(.5)


def tactil():
    """en el teléfono: arrastrar el punto de la gráfica mueve el ángulo; botones de 44 px"""
    abre(390, 844); ang(); time.sleep(.4); p.js("document.querySelector('.fz-ga').scrollIntoView({block:'center'})"); time.sleep(.3); r = p.js("const r=document.querySelector('.fz-ga svg').getBoundingClientRect();return [r.left,r.top,r.width,r.height]")
    for k, x in (("mousePressed", .4), ("mouseMoved", .6), ("mouseMoved", .8), ("mouseReleased", .8)): p.ws.call("Input.dispatchMouseEvent", type=k, x=r[0] + r[2] * x, y=r[1] + r[3] * .5, button="left", buttons=1, clickCount=1); time.sleep(.15)
    time.sleep(.4); a = st()["ang"]["a"]; chk(abs(a - 20) < 1.2, "arrastrar la gráfica pone el ángulo", round(a, 1)); shot("tactil")
    b = p.js("document.querySelectorAll('#fz details').forEach(d=>d.open=true);return [...document.querySelectorAll('#fz button:not(.fz-marks button,.u-lab),#fz select,#fz summary,#fz input')].filter(e=>e.getClientRects().length).map(e=>[e.className||e.tagName,Math.round(e.getBoundingClientRect().height)]).filter(e=>e[1]<44)"); chk(not b, "todo lo que se toca, de 44 px o más", b); fits("teléfono, todo abierto")


def fluido():
    """mover el ángulo y la velocidad, en PC y en un teléfono modesto (procesador 6 veces más lento)"""
    for w, h, cpu, tope in ((1366, 768, 1, 25), (390, 844, 6, 45)):
        abre(w, h, "triplane", cpu=cpu); time.sleep(2)                       # (el más pesado de calcular: con uno sencillo no se notaban los tirones)
        for que, eje in (("vuelo recto", ".fz-rv"), ("ángulo", ".fz-ra"), ("velocidad con el ángulo puesto", ".fz-rv")):
            if eje == ".fz-ra": ang(); time.sleep(1)
            r = p.js("""const r=document.querySelector('%s'),a=+r.min,b=+r.max,T=[];let t0=performance.now(),z=t0;await new Promise(ok=>{const f=(t)=>{const n=performance.now();T.push(n-z);z=n;const k=(n-t0)/4000;if(k>=1)return ok();r.value=a+(b-a)*k;r.dispatchEvent(new Event('input'));requestAnimationFrame(f)};requestAnimationFrame(f)});T.sort((x,y)=>x-y);return [T.reduce((s,x)=>s+x,0)/T.length,T[Math.floor(T.length*.95)],T.length]""" % eje)
            chk(r[0] < tope, f"{w}×{h} ×{cpu} {que}: {1000 / r[0]:.0f} cuadros por segundo", [round(x, 1) for x in r])


def medidas_ang():
    """en las cuatro pantallas y los dos idiomas, con el ángulo por debajo y por encima del máximo"""
    for w, h in ((1920, 960), (1366, 768), (390, 844), (360, 640)):
        for lang in ("es", "en"):
            abre(w, h, "trainer", lang); ang()
            for a in (8, 23):
                ang(a); time.sleep(1.5); shot(f"ang_{w}_{lang}_{a}")
                r = p.js("""const q=(s)=>{const e=document.querySelector(s);return e&&e.getClientRects().length?e.getBoundingClientRect():null},b=q('.fz-3d'),L=['.fz-live','.fz-key','.fz-tag'].map(s=>[s,q(s)]),x=q('.fz-x'),cruza=(a,c)=>a.left<c.right-1&&c.left<a.right-1&&a.top<c.bottom-1&&c.top<a.bottom-1,o=[];
                  for(const [s,r] of L){if(!r){o.push('falta '+s);continue}if(r.left<b.left||r.right>b.right+.5||r.top<b.top||r.bottom>b.bottom+.5)o.push('fuera '+s)}if(cruza(L[0][1],x))o.push('frase y x');if(cruza(L[0][1],L[1][1]))o.push('frase y leyenda');if(cruza(L[1][1],L[2][1]))o.push('etiqueta y leyenda');for(const s of ['.fz-ra','.fz-rv'])if(q(s).bottom>innerHeight)o.push('no se ve '+s);return o""")
                chk(not r, f"{w}×{h} {lang} {a}°", r)
            p.js("document.querySelectorAll('#fz details').forEach(d=>d.open=true)"); time.sleep(.3); fits(f"{w}×{h} {lang}"); p.js("document.querySelector('.fz-eqd').scrollIntoView()"); shot(f"eq_{w}_{lang}"); p.js("document.querySelector('.fz-ctas').scrollIntoView()"); shot(f"ctas_{w}_{lang}")
            if lang == "en":
                import re
                t = p.js("return document.querySelector('#fz').innerText"); es = re.findall(r"[^.\n]*(?:[áéíóúñ¿«]|\b(?:ala|fuerza|que|con|peso|punta|hélice|motor de)\b)[^.\n]*", t); chk(not es, "en inglés no queda español", es)


try:
    for w in WHAT: print(w); globals()[w]()
    e = [x for x in (p.errors if p else []) if "favicon" not in x]; chk(not e, "sin errores en la consola", e[:4])
finally:
    if p: p.close()
print(f"{ok} bien, {bad} mal"); sys.exit(bad > 0)
