"""Las alas nuevas de foamboard en la página, de punta a punta y con ratón de verdad: tarjeta, corte, 3D, «Armar paso a paso», «Por partes» y «Trazar».
Uso: python3 test_foamwings_chain_ui.py [URL] [--shots CARPETA] [--cport 9486] [--gpu] [avión[/tamaño][=técnica]…]
Sin nombres: diez aviones con perfiles distintos. No arranca ningún servidor. «tpl:trainer» = plantilla clásica."""
import json, os, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from ui_cdp import Page  # noqa: E402
from ui_gpu import on_gpu  # noqa: E402

A = sys.argv[1:]


def opt(k, d=None):
    if k in A:
        i = A.index(k)
        v = A[i + 1]
        del A[i:i + 2]
        return v
    return d


SH, CP = opt("--shots", "/tmp/fwc"), int(opt("--cport", "9486"))
URL = next((a for a in A if a.startswith("http")), "http://127.0.0.1:8083/avion")
WHAT = [a for a in A if not a.startswith(("http", "--"))] or ["trainer", "glider", "aero3d", "fw_zagi", "bipe_aero", "warbird", "cargo", "canard", "pylon", "jet_edf"]
URL += "" if "lang=" in URL else ("&" if "?" in URL else "?") + "lang=es"      # (la página habla inglés si no se le dice nada)
os.makedirs(SH, exist_ok=True)
ok = bad = 0
F, T, W = "window.plane.fold.", "window.plane.trace.", "window.plane.foamWing."


def chk(c, msg):
    global ok, bad
    if c:
        ok += 1
    else:
        bad += 1
        print("  ✗", msg, flush=True)
    return c


def shot(n):
    time.sleep(0.4)
    p.shot(os.path.join(SH, n + ".png"))


def clean():
    p.js("document.querySelectorAll('dialog[open]').forEach(d => d.close()); const h = document.querySelector('#trace-how'); if (h) h.hidden = true; document.querySelectorAll('.toast button').forEach(b => b.click()); return 1")


def still(t=90):
    time.sleep(0.2)
    return p.wait(f"!{F}state().moving", t)


def one(name):
    global bad
    nm, _, tech = name.partition("=")
    tag = nm.replace("/", "_").replace(":", "_") + ("_" + tech if tech else "")
    b0 = bad
    p.errors.clear()
    if nm.startswith("tpl:"):
        p.js(f"window.plane.template({json.dumps(nm[4:])}); window.plane.method('foamboard'); return 1")
    else:
        t, _, size = nm.partition("/")
        d = json.load(open(os.path.join(HERE, "designs", t + ".json")))["designs"][size or "def"]
        d = dict(d, build={"method": "foamboard"}, foam={"wing_method": tech or "auto"})
        p.js(f"window.plane.load({json.dumps(d)}); window.plane.method('foamboard'); return 1")
    p.settle(400)
    clean()
    if nm.startswith("tpl:"):
        p.js(f"{W}set({json.dumps(tech or 'auto')}); return 1")
    p.js("window.plane.step(3); return 1")
    chk(p.wait(f"{W}state().fresh", 120), f"{tag}: llega la técnica del ala")
    s = p.js(f"return {W}state()")
    pl = p.js("const r = await window.plane.foamPlans(); return {src: r.source, tech: r.summary.wing_tech, info: Object.fromEntries(Object.entries(r.summary.wing_info || {}).map(([k, v]) => [k, {m: v.mass_g, pct: v.fit.pct}])), n: (r.model3d || r.wing3d || []).length}")
    chk(pl["src"] == "servidor" and pl["tech"] and pl["tech"].get("wing") == s["chosen"], f"{tag}: los planos llevan {pl['tech']} y la tarjeta {s['chosen']}")
    chk(abs(pl["info"]["wing"]["m"] - (s["mass_g"] if s["kind"] == "wing" else pl["info"]["wing"]["m"])) < 1 + 0.03 * s["mass_g"], f"{tag}: el peso del ala en los planos {pl['info']} y en la tarjeta {s['mass_g']}")
    time.sleep(0.6)
    shot(tag + "_1_metodo")
    # «Trazar» y «Armar» a la vista en todos los pasos, también con el corte abierto (spec, 22 dic 21:50)
    p.js(f"{W}dock(true); return 1")
    for k in range(5):
        r = p.js(f"window.plane.step({k}); await new Promise(r => setTimeout(r, 250)); return ['.trace-open', '.fold-open'].map((s) => {{ const e = document.querySelector(s), b = e.getBoundingClientRect(), q = document.elementFromPoint(b.left + b.width / 2, b.top + b.height / 2); return !!q && (q === e || e.contains(q)); }})")
        chk(all(r), f"{tag}: en el paso {k + 1} no se pueden tocar «Trazar» y «Armar» {r}")
    p.js("window.plane.step(3); return 1")
    # 3D: las piezas del servidor, con su número
    p.js(f"{W}dock(false); return 1")
    n3 = p.js("return window.plane.plansView().plates")
    chk(n3 >= pl["n"] > 5, f"{tag}: en el 3D hay {n3} placas y el servidor manda {pl['n']}")
    fly = p.js("const e = document.querySelector('#stats .wg-fly'); return e ? e.innerText : ''") or ""
    chk("Parecido del perfil" in fly, f"{tag}: la ficha de vuelo no habla del perfil hecho de espuma")
    # armar paso a paso
    t0 = time.time()
    p.js(f"{F}open(); return 1")
    good = chk(p.wait(f"(() => {{ const s = {F}state(); return s.error || (s.open && !s.loading && s.steps > 0); }})()", 180), f"{tag}: abre el taller")
    e = p.js(f"return {F}state()")
    if good and chk(not e.get("error"), f"{tag}: el taller dice {e.get('error')}"):
        dt = time.time() - t0
        D = p.js(f"const d = {F}data(); return {{steps: d.steps.map(s => ({{t: s.title, x: s.text, n: s.n, c: s.copies.length, f: s.folds}})), joints: d.joints.length, letters: new Set(d.joints.map(j => j.letter)).size}}")
        S_ = D["steps"]
        close = [s for s in S_ if "cierra la cara de arriba" in s["t"].lower() or "cierra el extradós" in s["t"].lower()]
        inner = [s for s in S_ if any(k in s["t"].lower() for k in ("alma", "larguero", "costilla", "varilla")) and "servos" not in s["t"].lower() and "ala" in s["t"].lower()]
        if s["chosen"] in ("skin", "shells", "reflex"):
            chk(close and inner and min(q["n"] for q in inner) < min(q["n"] for q in close), f"{tag}: el ala se cierra (paso {[q['n'] for q in close]}) después de lo de dentro ({[q['n'] for q in inner]})")
        p.js(f"{F}speed(4); return 1")
        k = (close or S_)[0]["n"]
        p.js(f"{F}step({max(1, k - 1)}); return 1")
        still()
        shot(tag + "_2_dentro")
        p.js(f"{F}step({k}); return 1")
        still()
        shot(tag + "_3_cerrada")
        B = p.js(f"return {F}parts()")
        w = next((b for b in B if "ala" in b.get("name", b.get("title", "")).lower() or "ala" in b["id"].lower() or "wing" in b["id"].lower()), None)
        if chk(w, f"{tag}: «Por partes» no trae el ala ({[b['id'] for b in B]})"):
            p.js(f"{F}block({json.dumps(w['id'])}); return 1")
            still()
            shot(tag + "_4_por_partes")
        p.js(f"{F}showAll(); return 1")
        p.js(f"{F}stage(3); return 1")
        still()
        shot(tag + "_5_armado")
        r = p.js(f"const r = {F}test(); return {{n: r.bad.length, e: r.bad.slice(0, 4)}}")
        chk(not r["n"], f"{tag}: la comprobación del taller: {r}")
        print(f"   {tag}: taller en {dt:.1f} s, {len(S_)} pasos, {D['joints']} uniones, {D['letters']} letras")
    p.js(f"{F}close(); return 1")
    # trazar
    p.js(f"{T}open(); return 1")
    if chk(p.wait(f"(() => {{ const s = {T}state(); return s.error || (s.open && !s.loading && s.ready !== false); }})()", 180), f"{tag}: abre el trazado"):
        p.wait(f"{T}state().error || {T}state().sheets > 0 || {T}state().total > 0", 120)
        s_ = p.js(f"return {T}state()")
        if chk(not s_.get("error"), f"{tag}: el trazado dice {s_.get('error')}"):
            p.js(f"try {{ {T}start(); }} catch (e) {{}} return 1")
            for q in ("rib_1a", "rib_1", "wing_1"):
                r = p.js(f"try {{ {T}piece({json.dumps(q)}); return JSON.stringify({T}state()); }} catch (e) {{ return ''; }}")
                if r and q in r:
                    break
            time.sleep(0.8)
            shot(tag + "_6_trazar")
    p.js(f"{T}close(); return 1")
    chk(not p.errors, f"{tag}: errores en la consola {p.errors[:3]}")
    print(f"{'bien' if bad == b0 else 'MAL '} {name}: {s['chosen']} · {s['before_g']} → {s['mass_g']} g · {pl['info']}", flush=True)


if "--gpu" in A:
    on_gpu()
p = Page(URL, 1366, 800, cport=CP)
try:
    p.ws.call("Emulation.setEmulatedMedia", features=[{"name": "prefers-reduced-motion", "value": "reduce"}])
    clean()
    for n in WHAT:
        try:
            one(n)
        except Exception as e:
            chk(False, f"{n}: {e!r}"[:700])
finally:
    p.close()
print(f"FIN {ok} bien, {bad} mal · fotos en {SH}")
sys.exit(1 if bad else 0)
