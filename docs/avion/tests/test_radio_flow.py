"""Servos, mandos y PicaSim como UNA sola cosa, en la página de verdad (Chrome sin ventana): poner solos → mover a mano → deshacer → cambiar a
foamboard → planos con sus piezas → guardar, recargar y abrir → equilibrio → PicaSim con esos recorridos.
Uso: docs/avion/tests/heavy.sh python3 docs/avion/tests/test_radio_flow.py [URL] [--shots CARPETA] [picasim] [avión…]   (servidor propio con MECH3D_PICASIM_DIR; por defecto :8064)
«avión» = tipo de designs/*.json, o tpl:<id> de una plantilla clásica o de ala volante."""
import base64
import io
import json
import os
import re
import sys
import time
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from ui_cdp import Page  # noqa: E402

A = sys.argv[1:]
SH = None
if "--shots" in A:
    i = A.index("--shots")
    SH = A[i + 1]
    del A[i:i + 2]
    os.makedirs(SH, exist_ok=True)
PICA = "picasim" in A             # en pausa por decisión del usuario (22 dic): sólo si se pide
A = [a for a in A if a != "picasim"]
URL = next((a for a in A if a.startswith("http")), "http://127.0.0.1:8064/avion")
NAMES = [a for a in A if not a.startswith("http")] or ["trainer", "tpl:sport", "fw_zagi", "tpl:fw09", "biplane", "canard", "sailplane_v", "delta_edf", "twin", "bush", "jet_edf", "floatplane"]
R = "window.plane.radio"
ok, fails = 0, []
p = None


def chk(c, m):
    global ok
    if c:
        ok += 1
    else:
        fails.append(m)
        print("  ✗", m, flush=True)
    return c


def js(c):
    return p.js(c)


def draw(on):
    """sin tarjeta gráfica dibujar es lento: en estas pruebas de lógica se dibuja sólo para las fotos"""
    js("const r = window.plane._view.renderer; window.__render = window.__render || r.render; r.render = %s; window.plane._view.req(); return 1" % ("window.__render" if on else "() => {}"))


def st():
    return js(f"return {R}.state()")


def load(n):
    js(f"{R}.close(); return 1")
    if n.startswith("tpl:"):
        js("const G = await import('/static/plane/geom.js?v=3'); window.plane.load(G.fromTemplate(%s)); return 1" % json.dumps(n[4:]))
    else:
        d = json.load(open(os.path.join(HERE, "designs", n + ".json")))["designs"]["def"]
        js(f"window.plane.load({json.dumps(d)}); return 1")
    js("window.plane.method('print3d'); return 1")
    p.settle(300)


def red():
    return js(f"return {R}.warnings().filter((w) => w.level === 'red').map((w) => w.code + ' ' + (w.servo || w.link))")


def radio():
    return js("const r = window.plane.design().radio; return r ? JSON.parse(JSON.stringify(r)) : null")


def one(n):
    load(n)
    # --- solos, en impreso
    js(f"{R}.open('place'); await {R}.auto(); await {R}.settled(); return 1")
    r0 = radio()
    if not chk(r0 and r0["servos"] and r0.get("auto"), f"{n}: no puso servos"):
        return
    chk(not red(), f"{n}: avisos rojos al ponerlos solos {red()}")
    ns = len(r0["servos"])
    m = js(f"return {R}.masses()")
    c = js(f"return {R}.check()")
    g = sum(q[0] for q in m)
    chk(abs(g - sum(q["g"] for q in c["masses"])) < 1e-6 and g >= 3 * ns, f"{n}: pesos de los servos {g}")
    # «Equilibrio»: los servos cuentan donde están
    rows = js("const B = await import('/static/plane/balanceLab.js'); const d = window.plane.design(), q = window.plane.balance() ? 'kit' : 'simple'; const a = B.loadingModel(d, [], null), b = B.loadingModel(d, [], null, null); const G = (m) => m.rows.find((r) => r.id === 'gear'); return [q, G(a).g, G(b).g, G(a).x]")
    chk(abs(rows[1] - (float(js("return +window.plane.design().mass.rx_esc_g || 35")) + g)) < 0.01, f"{n}: el equilibrio no cuenta los servos puestos {rows}")
    # --- todos los mandos se mueven y dice lo que hace
    a = js(f"return {R}.stick({{ail: 1}})")
    if any(k.endswith(".R") for k in a):
        s = js(f"return {R}.state().sentence")
        chk(not s["wrong"], f"{n}: algo va al revés {s}")
    js(f"{R}.stick({{}}); return 1")
    # --- a mano: arrastrar equivale a cambiar `at`; se copia al otro lado y deja de seguir solo
    js(f"{R}.tab('place'); return 1")
    w = next((s for s in r0["servos"] if s["mount"] != "fuselage"), None)
    if w:
        z = c["zones"].get(w["id"]) if isinstance(c.get("zones"), dict) else None
        to = round(z["ok"][0][0] + 0.3 * (z["ok"][0][1] - z["ok"][0][0]), 4) if z and z.get("ok") else 0.5
        js(f"await {R}.set({json.dumps(w['id'])}, {{at: {to}, pos: null}}); return 1")
        r1 = radio()
        s1 = next(s for s in r1["servos"] if s["id"] == w["id"])
        chk(abs(s1["at"] - to) < 0.02 and not r1.get("auto"), f"{n}: no guardó el servo movido {s1['at']} ≠ {to}, auto={r1.get('auto')}")
        js("window.plane.undo(); return 1")
        js(f"await {R}.settled(); return 1")
        chk(radio() == r0, f"{n}: deshacer no devolvió los servos")
        js("window.plane.redo(); return 1")
        js(f"await {R}.settled(); return 1")
        chk(radio() == r1, f"{n}: rehacer no volvió al movido")
        js("window.plane.undo(); return 1")
        js(f"await {R}.settled(); return 1")
    # --- el avión cambia: los puestos solos lo siguen
    js("window.plane.set('wing.root_chord', Math.round(window.plane.design().wing.root_chord * 1.12)); return 1")
    p.settle(300)
    js(f"await {R}.settled(); return 1")
    chk(not red(), f"{n}: tras cambiar la cuerda, rojos {red()}")
    chk(radio() == r0, f"{n}: seguir al avión no debe escribir en el diseño (rompería deshacer)")
    js("window.plane.undo(); return 1")
    # --- foamboard
    js("window.plane.method('foamboard'); return 1")
    p.settle(300)
    js(f"await {R}.settled(); return 1")
    chk(not red(), f"{n}: en foamboard, rojos {red()}")
    pl = js("return await fetch('/api/plane/foam', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(window.plane.design())}).then((r) => r.json()).then((j) => [j.parts.filter((q) => q.group === 'radio').map((q) => q.id), j.summary && JSON.stringify(j.summary.steps || '').includes('servo'), j.radio, j.warnings])")
    kf = js(f"return {R}.check()")
    horns = {"horn_" + l["control"].replace(".", "_") for l in kf["links"] if l["ok"]}
    chk(set(q for q in pl[0] if q.startswith("horn_")) == horns, f"{n}: cuernos de los planos {pl[0]} ≠ página {sorted(horns)}")
    chk(pl[2] and pl[2]["ok"], f"{n}: planos con servos mal {pl[2]}")
    js(f"{R}.stick({{ail: 1, ele: 1, rud: 1}}); return 1")
    s = st()
    chk(s["source"] == "foam" and s["moving"] >= 2 and not s["sentence"]["wrong"], f"{n}: foamboard no se mueve bien {s['source'], s['moving'], s['sentence']}")
    if SH:
        draw(True)
        time.sleep(1.5)
        p.shot(os.path.join(SH, n.replace(":", "_") + "_foam.png"))
        draw(False)
    # --- taller de doblado y trazado: no chocan
    if js("return !!(window.plane.fold && window.plane.fold.open)"):
        f = js("try { await window.plane.fold.open(); await new Promise((f) => setTimeout(f, 900)); return [window.plane.radio.state().open, !!document.querySelector('body.radio-on')] } catch (e) { return String(e) }")
        chk(f == [False, False], f"{n}: abrir «Armar» deja abiertos los servos {f}")
        js(f"{R}.open('test'); await {R}.settled(); return 1")
        f = js("const f = window.plane.fold; return [window.plane.radio.state().open, f.state ? !!f.state().open : null]")
        chk(f[0] and not f[1], f"{n}: abrir los servos deja abierto «Armar» {f}")
    # --- guardar, recargar, abrir
    js(f"{R}.close(); window.plane.method('print3d'); return 1")
    p.settle(300)
    name = "prueba " + n.replace(":", "_")
    js(f"window.plane.set('name', {json.dumps(name)}); return 1")
    p.settle(700)
    before = js("return JSON.stringify(window.plane.design())")
    p.goto(URL)
    time.sleep(0.8)
    draw(False)
    js("navigator.getGamepads = () => [null, null, null, null]; return 1")
    if js("return !!document.querySelector('dialog[open]')"):
        p.key("Escape")
        time.sleep(0.2)
    d2 = json.loads(js("return JSON.stringify(window.plane.design())"))
    chk(d2.get("radio") == json.loads(before).get("radio"), f"{n}: al recargar la página se perdieron los servos")
    js(f"window.plane.load(JSON.parse({json.dumps(before)})); {R}.open('place'); await {R}.settled(); return 1")
    chk(st()["servos"] == ns and not red(), f"{n}: al abrir el .json, {st()['servos']} servos (eran {ns}), rojos {red()}")
    # --- PicaSim lleva los recorridos de «Servos y mandos»
    for kind in ("print3d", "foamboard") if PICA else ():
        xm = {}
        for tr in (None, 0.5):
            z = js("const d = JSON.parse(JSON.stringify(window.plane.design())); %s const r = await fetch('/api/plane/picasim/zip', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({design: d, kind: '%s'})}); if (!r.ok) return await r.text(); const b = new Uint8Array(await r.arrayBuffer()); let s = ''; for (const c of b) s += String.fromCharCode(c); return 'ZIP' + btoa(s)"
                   % ("" if tr is None else f"for (const k in d.radio.travel) d.radio.travel[k] *= {tr};", kind))
            if not chk(z.startswith("ZIP"), f"{n} {kind}: PicaSim {z[:200]}"):
                break
            Z = zipfile.ZipFile(io.BytesIO(base64.b64decode(z[3:])))
            x = Z.read(next(q for q in Z.namelist() if q.endswith("eroplane.xml") and "UserData" in q)).decode()
            xm[tr] = []                                       # grados que mueve cada canal en cada paño: degreesPerControl × controlPerChannelN
            for el in re.findall(r"<(?!Prop|Engine)[^>]*degreesPerControl[^>]*>", x):
                dg = float(re.search(r'degreesPerControl="([-\d.e]+)"', el)[1])
                xm[tr] += [abs(dg * float(v)) for k, v in re.findall(r'(controlPerChannel\d+)="([-\d.e]+)"', el) if abs(float(v)) > 1e-6]
            if tr is None:
                rep = js("const r = await fetch('/api/plane/picasim/check', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({design: window.plane.design(), kind: '%s'})}); return await r.json()" % kind)
                nt = json.dumps(rep, ensure_ascii=False)
                chk("No se pudieron leer los servos" not in nt and "no tiene un servo" not in nt, f"{n} {kind}: PicaSim no leyó los servos: {nt[:300]}")
        if len(xm) == 2 and chk(len(xm[None]) == len(xm[0.5]) and xm[None], f"{n} {kind}: PicaSim sin mandos {xm}"):
            q = [b / a for a, b in zip(xm[None], xm[0.5])]
            chk(all(0.35 < v < 0.65 for v in q), f"{n} {kind}: la mitad de recorrido no llega a PicaSim {[round(v, 2) for v in q]}")
    print(f"  {n}: {ns} servos, listo ({ok} bien, {len(fails)} mal)", flush=True)


def race():
    """cambiar de avión mientras el servidor busca sitio: los servos son del avión nuevo, y una respuesta vieja no pisa a la nueva"""
    load("trainer")
    js(f"{R}.open('place'); window.__a = {R}.auto(); return 1")
    d = json.load(open(os.path.join(HERE, "designs", "fw_zagi.json")))["designs"]["def"]
    js(f"window.plane.load({json.dumps(d)}); return 1")
    js(f"await window.__a; await {R}.settled(); return 1")
    r = radio()
    chk(r and {s["surface"] for s in r["servos"]} == {"wing"} and all("elevon" in l["control"] or ".c" in l["control"] for l in r["links"]), f"carrera: servos de otro avión {r and [l['control'] for l in r['links']]}")
    chk(st()["servos"] == len(r["servos"]) and not red(), "carrera: la página no enseña los del avión nuevo")


if __name__ == "__main__":
    p = Page(URL, 1600, 900, cport=9600 + os.getpid() % 90)
    try:
        time.sleep(1)
        if js("return !!document.querySelector('dialog[open]')"):
            p.key("Escape")
            time.sleep(0.3)
        js("navigator.getGamepads = () => [null, null, null, null]; return 1")
        draw(False)
        race()
        for n in NAMES:
            try:
                one(n)
            except Exception as e:  # noqa: BLE001
                chk(False, f"{n}: se cortó: {e}")
        p.pump()
        chk(not p.errors, f"errores de consola: {p.errors[:6]}")
        chk(not p.failed, f"peticiones fallidas: {p.failed[:6]}")
    finally:
        p.close()
    print(f"{ok} bien, {len(fails)} mal")
    for f in fails:
        print("  ✗", f)
    sys.exit(1 if fails else 0)
