"""Pruebas de la página «¿Cómo hacer el ala?» (foamwings.js, foamwinggeo.js). No arranca ningún servidor.
Uso: python3 test_foamwings_ui.py geo  [URL] [diseño…]   corte y recomendación del navegador = los del servidor (con node, sin Chrome)
     python3 test_foamwings_ui.py ui   [URL] [--shots CARPETA]   tarjetas, corte grande, antes/ahora, cambio de perfil, elección a mano, «Mejorar el ala»
     python3 test_foamwings_ui.py ui2  [URL] [--shots CARPETA]   diseño guardado, paso del ala, ventana de perfiles, biplano y ala volante
     python3 test_foamwings_ui.py size [URL] [--shots CARPETA]   1280, 1024, 777 y 390 px: nada se sale, botones que se pueden tocar
     python3 test_foamwings_ui.py off  [URL]   servidor sin la ruta o con error: la página sigue sirviendo
URL por defecto: http://127.0.0.1:8082/avion"""
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
args = sys.argv[1:]
SH = None
if "--shots" in args:
    i = args.index("--shots")
    SH = args[i + 1]
    del args[i:i + 2]
    os.makedirs(SH, exist_ok=True)
URL = next((a for a in args if a.startswith("http")), "http://127.0.0.1:8082/avion")
args = [a for a in args if not a.startswith("http")]
GPU = "--gpu" in args
args = [a for a in args if a != "--gpu"]
MODE, WHAT = (args[0] if args else "ui"), args[1:]
BASE = URL.rsplit("/", 1)[0]
URL += "" if "lang=" in URL else "?lang=es"                                     # (la página habla inglés si no se le dice nada)
ok = bad = 0


def chk(c, msg):
    global ok, bad
    if c:
        ok += 1
    else:
        bad += 1
        print("  ✗", msg, flush=True)


def design(name):
    name, _, size = name.partition("/")
    d = json.load(open(os.path.join(HERE, "designs", name + ".json")))["designs"][size or "def"]
    return d


def post(path, body):
    r = urllib.request.Request(BASE + path, json.dumps(body).encode(), {"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(r, timeout=120))


# ---------------------------------------------------------------------------------------------- el corte del navegador contra el del servidor
NODE = r"""
import { readFileSync } from 'node:fs';
const G = await import('./foamwinggeo.js'), A = await import('./airfoil.js'), F = await import('./foamgeo.js');
const { items, af } = JSON.parse(readFileSync(process.argv[2]));
const res = {}; for (const [id, pts] of Object.entries(af)) res[id] = A.resample(pts);
const getAf = (id) => res[id] || A.resample(A.naca4((/(\d{4})/.exec(id || '') || [0, '0012'])[1]));
const seg = (p, Q) => { let m = 1e9; for (let i = 1; i < Q.length; i++) { const [ax, az] = Q[i - 1], dx = Q[i][0] - ax, dz = Q[i][1] - az, u = Math.min(1, Math.max(0, ((p[0] - ax) * dx + (p[1] - az) * dz) / (dx * dx + dz * dz || 1))); m = Math.min(m, Math.hypot(p[0] - ax - u * dx, p[1] - az - u * dz)); } return m; };
const far = (P, Q) => Math.max(...P.map((p) => seg(p, Q)), ...Q.map((p) => seg(p, P)));
const out = [];
for (const { name, d, r } of items) for (const s of r.surfaces) {
  const q = G.station(d, s.kind, getAf, F.foamOf(d)), rec = G.recommend(q);
  out.push({ name, kind: s.kind, id: 'rec', a: rec.id, b: s.recommended, ca: rec.class, cb: s.airfoil.class });
  for (const o of s.options) if (o.section) {
    const t1 = performance.now(), c = G.localCut(q, o.id, o.rods), n = (P, w) => P.filter((p) => p.what === w).length, W = [...new Set([...c.pieces, ...o.section.pieces].map((p) => p.what))].filter((w) => n(c.pieces, w) !== n(o.section.pieces, w)), f = G.fitOf(c);
    const ms = performance.now() - t1; let pz = 0, sx = 0;                  // sx: lo que se corre el larguero (en el servidor va recto de punta a punta de cada tramo)
    c.pieces.forEach((p, i) => { const e = o.section.pieces.filter((z) => z.what === p.what)[c.pieces.filter((z, j) => j < i && z.what === p.what).length]; if (!e) return; const v = far([...p.poly, p.poly[0]], [...e.poly, e.poly[0]]); if (['spar', 'rod', 'rib'].includes(p.what)) sx = Math.max(sx, v); else pz = Math.max(pz, v); });
    out.push({ name, kind: s.kind, id: o.id, far: far(c.built, o.section.built), pz, sx, dc: Math.abs(c.chord - o.section.chord), W, pct: [f.pct, o.fit.pct], ms });
  }
}
console.log(JSON.stringify(out));
"""


def geo():
    names = WHAT or ["trainer", "bipe_aero", "glider", "aero3d", "warbird", "cargo", "fw_zagi", "pylon"]
    items, af = [], {}
    for n in names:
        d = dict(design(n), build={"method": "foamboard"}, foam={"wing_method": "auto"})
        t0 = time.time()
        r = post("/api/plane/foam/wings", d)
        print(f"  {n}: el servidor tarda {time.time() - t0:.1f} s", flush=True)
        items.append({"name": n, "d": d, "r": r})
        for k in ("wing", "wing2", "wing3"):
            for key in ("airfoil", "tip_airfoil"):
                a = (d.get(k) or {}).get(key)
                if a and a not in af:
                    af[a] = json.load(urllib.request.urlopen(BASE + "/api/plane/airfoil/" + urllib.parse.quote(a, safe=""), timeout=60))["pts"]
    src = os.path.join(HERE, "../../../app/static/plane")
    with tempfile.TemporaryDirectory() as t:
        for f in os.listdir(src):
            if f.endswith(".js"):
                open(os.path.join(t, f), "w").write(open(os.path.join(src, f)).read())
        open(os.path.join(t, "package.json"), "w").write('{"type":"module"}')
        open(os.path.join(t, "run.js"), "w").write(NODE)
        json.dump({"items": items, "af": af}, open(os.path.join(t, "in.json"), "w"))
        q = subprocess.run(["node", "run.js", "in.json"], cwd=t, capture_output=True, text=True)
    if q.returncode:
        print(q.stderr[-1500:])
        sys.exit(1)
    for x in json.loads(q.stdout):
        w = f"{x['name']} {x['kind']}"
        if x["id"] == "rec":
            chk(x["a"] == x["b"] and x["ca"] == x["cb"], f"{w}: recomienda {x['a']} ({x['ca']}), el servidor {x['b']} ({x['cb']})")
            continue
        print(f"  {w} {x['id']}: contorno a {x['far']:.2f} mm, piezas a {x['pz']:.2f} mm, parecido {x['pct'][0]} / {x['pct'][1]} %, {x['ms']:.0f} ms")
        # (en las placas en escalón el contorno del servidor va muestreado y el escalón sale inclinado: ahí mandan las piezas)
        d = x["pz"] if x["id"] == "kfm" else max(x["far"], x["pz"])
        chk(d < 0.6 + x["dc"], f"{w} {x['id']}: se separa {d:.2f} mm (cuerda {x['dc']:.1f} mm distinta)")
        chk(x["sx"] < 6, f"{w} {x['id']}: el larguero sale {x['sx']:.1f} mm corrido")
        chk(not x["W"], f"{w} {x['id']}: no coinciden las piezas {x['W']}")
        chk(x["ms"] < 60, f"{w} {x['id']}: tarda {x['ms']:.0f} ms")


# ---------------------------------------------------------------------------------------------- la página, con Chrome y ratón de verdad
W = "window.plane.foamWing."


def st():
    return p.js(f"return {W}state()")


def shot(n):
    if SH:
        time.sleep(0.25)
        p.shot(os.path.join(SH, n + ".png"))


def close_dlg():
    p.js("document.querySelectorAll('dialog[open]').forEach(d => d.close()); const h = document.querySelector('#trace-how'); if (h) h.hidden = true; document.querySelectorAll('.toast button').forEach(b => b.click()); return 1")


def load(name, foam=None, step=3):
    d = design(name)
    if foam is not None:
        d = dict(d, build={"method": "foamboard"}, foam=foam)
    p.js(f"window.plane.load({json.dumps(d)}); window.plane.method('foamboard'); return 1")
    p.settle(300)
    close_dlg()
    p.js(f"window.plane.step({step}); return 1")
    chk(p.wait(f"{W}state().fresh", 90), f"{name}: llega la respuesta del servidor")
    time.sleep(0.2)


def txt(sel):
    return p.js(f"const e = document.querySelector({json.dumps(sel)}); return e ? e.innerText : ''") or ""


def open_page(w=1280, h=720, mobile=False):
    global p
    from ui_cdp import Page
    if GPU:                                                                    # (con la máquina llena, dibujar por programa tarda minutos)
        from ui_gpu import on_gpu
        on_gpu()
    p = Page(URL, w, h, cport={"ui": 9482, "ui2": 9483, "size": 9484, "off": 9485}[MODE], mobile=mobile)
    p.ws.call("Emulation.setEmulatedMedia", features=[{"name": "prefers-reduced-motion", "value": "reduce"}])
    close_dlg()


def ui():
    load("trainer")
    s = st()
    chk(s["method"] == "auto" and not s["manual"] and s["chosen"] == s["recommended"] == "skin", f"diseño nuevo: automático y piel ligera ({s['method']}, {s['chosen']})")
    chk(s["dock"], "el corte grande sale en el paso «Método»")
    chk(s["mass_g"] < 0.85 * s["before_g"], f"pesa menos que antes ({s['before_g']} → {s['mass_g']} g)")
    n = p.js("return [...document.querySelectorAll('#wg-step .wg-card')].map(e => [e.dataset.id, e.innerText])")
    chk(len(n) == 1 and n[0][0] == "skin" and "Recomendada" in n[0][1] and "%" in n[0][1] and " g" in n[0][1], f"una sola tarjeta de entrada, la recomendada {n}")
    m = txt("#wg-step .wg-mass")
    chk("Peso" in m and "−" in m and "%" in m, f"peso y lo que baja: {m!r}")
    chk("de antes" in m or "son" in p.js("return document.querySelector('#wg-step .wg-mass .u-lab').dataset.tip"), "el de antes, en la ayuda")
    chk("estimada" in txt("#wg-step .wg-str"), "la resistencia dice que es una estimación")
    # dibujo a escala: lo que mide el perfil a lo largo y a lo alto, con la misma escala
    q = p.js(f"const b = document.querySelector('#wg-dock [data-what=af]').getBBox(), a = {W}cut().airfoil, X = a.map(v => v[0]), Z = a.map(v => v[1]); return [b.width / (Math.max(...X) - Math.min(...X)), b.height / (Math.max(...Z) - Math.min(...Z)), b.width]")
    chk(abs(q[0] / q[1] - 1) < 0.02 and q[2] > 400, f"a escala: {q[0]:.2f} px/mm a lo largo, {q[1]:.2f} a lo alto; {q[2]:.0f} px de ancho")
    w = p.js("return [...new Set([...document.querySelectorAll('#wg-dock [data-what]')].map(e => e.dataset.what))]")
    chk({"paper", "skin_up", "skin_low", "spar", "rib", "af", "nose"} <= set(w), f"se ven papel, espuma, larguero y costilla {w}")
    shot("ui_1_ahora")
    p.click('#wg-dock [data-id="before"]')
    chk(st()["mode"] == "before" and "antes" in txt("#wg-dock header"), "botón «Antes»")
    shot("ui_2_antes")
    p.click('#wg-dock [data-id="now"]')
    p.click('#wg-dock [data-wg="names"]')
    chk(p.js("return document.querySelectorAll('#wg-dock .wg-lb').length") == 0, "se quitan los nombres")
    p.click('#wg-dock [data-wg="names"]')
    chk(p.js("return document.querySelectorAll('#wg-dock .wg-lb').length") >= 4, "vuelven los nombres")
    p.click('#wg-dock [data-wg="dock"]')
    chk(not st()["dock"], "se oculta el corte")
    p.click('#wg-dock .wg-pill')
    chk(st()["dock"], "se vuelve a abrir")
    # otras formas
    p.click('#wg-step [data-wg="more"]')
    n = p.js("return [...document.querySelectorAll('#wg-step .wg-card')].map(e => e.dataset.id)")
    chk(len(n) >= 3 and "kfm" in n, f"otras formas {n}")
    chk("No disponibles" in txt("#wg-step") and p.js("return [...document.querySelectorAll('#wg-step .wg-no div b')].every((e) => e.dataset.tip)"), "dice cuáles no y, en la ayuda, por qué")
    shot("ui_3_otras")
    before = p.js("return window.plane.design().foam.wing_method")
    t0 = p.js("return performance.now()")
    p.click('#wg-step .wg-card[data-id="shells"]')
    s = st()
    chk(before == "auto" and s["method"] == "shells" and s["manual"] and s["fresh"], f"elegir a mano con un clic, sin volver a preguntar al servidor ({s['method']}, {s['fresh']})")
    # cambiar el perfil: instantáneo, no pisa lo elegido y avisa
    p.js("window.plane.airfoil('n0012-il'); window.plane.airfoil('mh45-il'); return 1")
    chk(p.wait("window.plane.airfoil('n0012-il').status === 'ok' && window.plane.airfoil('mh45-il').status === 'ok'", 60), "perfiles de prueba cargados")
    q = p.js(f"""const d0 = document.querySelector('#wg-dock [data-what=af]').getAttribute('d'), n0 = document.querySelector('#wg-dock [data-what=skin_up]').getAttribute('d'), t = performance.now();
        window.plane.set('wing.airfoil', 'mh45-il'); const ms = performance.now() - t, s = {W}state();
        return [ms, d0 !== document.querySelector('#wg-dock [data-what=af]').getAttribute('d'), n0 !== document.querySelector('#wg-dock [data-what=skin_up]').getAttribute('d'), s.fresh, s.local, s.fit && s.fit.pct]""")
    print(f"  cambiar de perfil: dibujo nuevo en {q[0]:.0f} ms, antes de que conteste el servidor")
    chk(q[1] and q[2] and not q[3] and q[4], f"el dibujo cambia al momento con las cuentas del navegador {q}")
    chk(q[0] < 400, f"tarda {q[0]:.0f} ms")
    chk(p.wait(f"{W}state().fresh", 90), "llega lo del servidor")
    s = st()
    print(f"  el servidor tardó {s['ms']} ms")
    chk(s["method"] == "shells" and s["recommended"] == "reflex", f"no pisa lo elegido a mano ({s['method']}; recomienda {s['recommended']})")
    chk("Usar la recomendada" in txt("#wg-step .wg-tip"), "lo ofrece en el panel")
    chk("Para este perfil conviene" in txt("#toasts"), "y con un aviso")
    shot("ui_4_a_mano")
    p.click('#wg-step .wg-tip button')
    s = st()
    chk(s["method"] == "auto" and s["chosen"] == "reflex", "«Usar la recomendada»")
    close_dlg()
    p.js("window.plane.set('wing.airfoil', 'n0012-il'); return 1")
    p.wait(f"{W}state().fresh", 90)
    s = st()
    chk(s["chosen"] == "shells" and not s["manual"] and "Técnica del ala" in txt("#toasts"), f"en automático cambia sola y lo dice ({s['chosen']})")
    shot("ui_5_simetrico")
    p.js("window.plane.undo(); return 1")
    p.settle(200)
    chk(p.js("return window.plane.design().wing.airfoil") == "mh45-il", "Deshacer")
    # opciones
    p.js("document.querySelector('#wg-step .wg-opt').open = true; return 1")
    p.click('#wg-step [data-wg-opt="peel"]')
    chk(p.js("return window.plane.design().foam.wing_opts.peel") is False, "quitar o dejar el papel de dentro")
    p.wait(f"{W}state().fresh", 90)


def ui2():
    # diseño guardado con el ala de antes: no cambia solo
    load("trainer", {"wing_method": "ft_fold"})
    s = st()
    chk(s["method"] == "ft_fold" and "Mejorar el ala" in txt("#wg-step"), f"guardado: sigue con su ala y ofrece mejorarla ({s['method']})")
    shot("ui_6_guardado")
    p.click('#wg-step [data-wg="improve"]')
    s = st()
    chk(s["method"] == "auto" and s["mass_g"] < s["before_g"], f"«Mejorar el ala»: {s['before_g']} → {s['mass_g']} g")
    # paso del ala: aviso pequeño y corte
    p.js("window.plane.step(0); return 1")
    time.sleep(0.3)
    p.js("const s = document.querySelector('#wg-chip').closest('details'); if (s) s.open = true; return 1")      # (la sección del perfil empieza cerrada)
    chk("En foamboard" in txt("#wg-chip"), f"paso del ala: {txt('#wg-chip')!r}")
    chk(not st()["dock"], "fuera de «Método» el corte no estorba")
    p.click('#wg-chip [data-wg="peek"]')
    chk(st()["dock"], "«Ver el corte» desde el paso del ala")
    shot("ui_7_paso_ala")
    # ventana de perfiles
    p.click('.afbtn[data-af="wing.airfoil"]')
    p.wait("document.querySelector('#af-cards .afcard[data-id=\"n0012-il\"]')", 60)
    p.wait("window.plane.airfoil('n0012-il').status === 'ok'", 60)
    p.wait('window.plane.ready()', 60)                         # (las tarjetas se redibujan mientras llegan las formas)
    time.sleep(0.3)
    p.click('#af-cards .afcard[data-id="n0012-il"]')
    q = p.js("const e = document.querySelector('#wg-pick'); return e ? [e.dataset.id, !!e.querySelector('svg [data-what=skin_up]'), e.innerText] : null")
    chk(q and q[0] == "n0012-il" and q[1] and "Dos conchas" in q[2], f"ventana de perfiles: cómo quedaría, al momento {q}")
    chk(p.wait("/\\d g/.test((document.querySelector('#wg-pick') || {}).innerText || '')", 90), "y luego su peso")
    shot("ui_8_perfiles")
    p.click('#af-prev [data-use]')
    p.wait(f"{W}state().fresh", 90)
    chk(st()["chosen"] == "shells", "al usarlo cambia la técnica")
    # dos alas
    load("bipe_aero")
    chk(p.js("return document.querySelectorAll('#wg-step .wg-tabs button').length") == 2, "biplano: dos pestañas")
    p.click('#wg-step [data-wg-only]')
    p.click('#wg-step .wg-tabs [data-id="wing2"]')
    p.click('#wg-step [data-wg="more"]') if not st()["more"] else None
    p.click('#wg-step .wg-card[data-id="skin"]')
    f = p.js("return window.plane.design().foam")
    chk(f.get("wing_methods") == {"wing2": "skin"} and f["wing_method"] == "auto", f"cambiar sólo un ala {f.get('wing_methods')}")
    chk(p.js(f"{W}pick('wing'); return {W}state().chosen") == "shells", "la otra sigue igual")
    shot("ui_9_biplano")
    # ala volante
    load("fw_zagi")
    s = st()
    chk(s["chosen"] == "reflex" and s["mass_g"], f"ala volante: {s['chosen']}, {s['before_g']} → {s['mass_g']} g")
    shot("ui_10_volante")
    # impresora 3D: nada de esto
    p.js("window.plane.method('print3d'); return 1")
    time.sleep(0.4)
    chk(p.js("return document.querySelector('#wg-dock').hidden && !document.querySelector('#wg-step') && !document.querySelector('#wg-chip')"), "en impresora 3D no sale nada")


def size():
    load("trainer")
    p.js(f"document.querySelector('#wg-step [data-wg=more]').click(); return 1")
    for w, h, mob in ((1280, 720, False), (1024, 768, True), (777, 900, True), (390, 800, True)):
        p.size(w, h, mob)
        time.sleep(0.8)
        q = p.js("""const vis = (e) => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; }, pr = document.querySelector('#step-body').getBoundingClientRect(), v = document.querySelector('#view').getBoundingClientRect(), out = [];
          for (const e of document.querySelectorAll('#wg-step *')) { if (!vis(e) || e.closest('svg')) continue; const r = e.getBoundingClientRect(); if (r.right > pr.right + 1 || r.left < pr.left - 1) out.push('panel ' + e.className); }
          const d = document.querySelector('#wg-dock'); if (vis(d) && v.width > 200) { for (const e of [d, ...d.querySelectorAll('button,footer,header,svg.wg-cut')].filter(vis)) { const r = e.getBoundingClientRect(); if (r.right > v.right + 1 || r.left < v.left - 1 || r.bottom > v.bottom + 1) out.push('corte ' + e.tagName + ' ' + e.className); } }
          if (%s) for (const e of document.querySelectorAll('#wg-step button, #wg-dock button')) { const r = e.getBoundingClientRect(); if (vis(e) && (r.height < 43.5 || r.width < 43.5)) out.push('pequeño ' + (e.dataset.wg || '') + ' ' + Math.round(r.width) + '×' + Math.round(r.height)); }
          return [out, v.width, d.getBoundingClientRect().height, v.height];""" % ("true" if mob else "false"))
        chk(not q[0], f"{w} px: {q[0][:6]}")
        print(f"  {w} px: zona del avión {q[1]:.0f} × {q[3]:.0f}, corte de {q[2]:.0f} px de alto")
        shot(f"size_{w}")


def off():
    p.js("window._f = window.fetch; window._st = 500; window.fetch = (u, o) => String(u).includes('/foam/wings') ? Promise.resolve(new Response('{\"detail\":\"prueba de error\"}', {status: window._st})) : window._f(u, o); return 1")
    d = design("trainer")
    p.js(f"window.plane.load({json.dumps(d)}); window.plane.method('foamboard'); return 1")
    p.settle(300)
    close_dlg()
    p.js("window.plane.step(3); return 1")
    p.wait(f"{W}state().error", 20)
    chk("prueba de error" in txt("#wg-step") and st()["dock"] and st()["local"], "con error: lo dice, y el dibujo sigue")
    shot("off_error")
    p.js("window.fetch = window._f; return 1")
    p.click('#wg-step [data-wg="retry"]')
    chk(p.wait(f"{W}state().fresh", 90), "«Reintentar»")
    p.js("window.fetch = (u, o) => String(u).includes('/foam/wings') ? Promise.resolve(new Response('{\"detail\":\"Not Found\"}', {status: 404})) : window._f(u, o); window.plane.set('wing.root_chord', 190); return 1")
    p.wait(f"{W}state().missing", 20)
    time.sleep(0.3)
    chk(p.js("return !!document.querySelector('[data-p=\"foam.wing_method\"]') && document.querySelector('#wg-dock').hidden"), "servidor sin actualizar: queda el selector de antes")
    shot("off_antiguo")


if MODE == "geo":
    geo()
else:
    open_page()
    try:
        try:
            {"ui": ui, "ui2": ui2, "size": size, "off": off}[MODE]()
        except Exception:
            shot("fallo_" + MODE)
            raise
        chk(not p.errors, f"sin errores en la consola {p.errors[:3]}")
        chk(not [x for x in p.failed if "airfoil" not in x], f"sin peticiones fallidas {p.failed[:3]}")
    finally:
        p.close()
print(f"{MODE}: {ok} bien, {bad} mal")
sys.exit(1 if bad else 0)
