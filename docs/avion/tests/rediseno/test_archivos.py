"""Baja TODOS los archivos de un avión tocando los botones de la página y los compara, uno a uno, entre dos servidores (antes y después del rediseño).
Uso: python test_archivos.py URL_ANTES URL_DESPUES [tipo…] [--solo impresora,foam,laser,balsa,otros]      (no arranca servidores; un Chrome cada vez)
De un ZIP compara cada archivo de dentro; de un PDF, quitando la fecha. 0 = idénticos."""
import base64
import hashlib
import io
import json
import os
import re
import sys
import time
import zipfile

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from ui_cdp import Page  # noqa: E402

A = [a for a in sys.argv[1:] if not a.startswith("--")]
SOLO = (sys.argv[sys.argv.index("--solo") + 1] if "--solo" in sys.argv else "impresora,foam,laser,balsa,otros").split(",")
if "--solo" in sys.argv:
    A.remove(",".join(SOLO))
HOOK = r"""window.__f = []; const O = URL.createObjectURL; URL.createObjectURL = (b) => { const u = O.call(URL, b); window.__f.push({ u, b }); return u; };
document.addEventListener('click', (e) => { const a = e.target.closest && e.target.closest('a[download]'); if (!a) return; e.preventDefault(); const x = window.__f.find((q) => q.u === a.href); if (x) x.name = a.download; }, true);
const F = window.fetch; window.__q = []; window.fetch = (u, o) => { if (o && o.method === 'POST' && /\/api\/plane\/(?!.*\/fold)/.test(String(u))) window.__q.push([String(u).replace(location.origin, ''), String(o.body || '')]); return F(u, o); };"""
SACA = r"""const x = window.__f.filter((q) => q.name && !q.v); if (!x.length) return null; const o = []; for (const q of x) { q.v = 1; const b = new Uint8Array(await q.b.arrayBuffer()); let s = ''; for (let i = 0; i < b.length; i += 32768) s += String.fromCharCode(...b.subarray(i, i + 32768)); o.push([q.name, btoa(s)]); } return o;"""


def huella(name, b):
    """{archivo de dentro: huella}"""
    if b[:2] == b"PK":
        out = {}
        for i in (z := zipfile.ZipFile(io.BytesIO(b))).infolist():
            out[i.filename] = huella(i.filename, z.read(i))[i.filename] if i.filename.lower().endswith((".pdf", ".step", ".stp", ".dxf", ".txt", ".json")) else hashlib.sha1(z.read(i)).hexdigest()
        return out
    if b[:4] == b"%PDF":
        b = re.sub(rb"/(CreationDate|ModDate)\s*\([^)]*\)|/ID\s*\[[^\]]*\]", b"", b)
    if name.lower().endswith(".dxf"):                                    # la fecha y los números al azar que ezdxf pone en cada archivo
        b = re.sub(rb"\$(TDCREATE|TDUCREATE|TDUPDATE|TDUUPDATE|FINGERPRINTGUID|VERSIONGUID)\r?\n[^\n]*\n[^\n]*\n", b"", b)
        b = re.sub(rb"\d+\.[\w.]+ @ \d{4}-\d\d-\d\dT[^\r\n]*", b"", b)
        b = re.sub(rb"\nCLASSES\r?\n.*?\nENDSEC", b"", b, count=1, flags=re.S)        # (ezdxf la escribe en otro orden cada vez)
    b = re.sub(rb"Fecha: \d{4}-\d\d-\d\d \d\d:\d\d", b"", b) if name.endswith(".txt") else re.sub(rb'"[0-9a-f]{32,64}"', b'""', b) if name.endswith("manifest.json") else b      # (la hora; y las huellas de esos DXF)
    b = re.sub(rb"(FILE_NAME\([^;]*;)", b"", b) if b[:12] == b"ISO-10303-21" else b
    return {name: hashlib.sha1(b).hexdigest()}


def saca(url, tipos):
    p, R = Page(url.rstrip("/") + "/workshop#new=trainer", 1440, 860, lang="es", ui="full"), {}

    def baja(k, js, t=150):
        t0 = time.time()
        p.js("document.querySelectorAll('#toasts > *').forEach((x) => x.remove()); window.__q.length = 0")
        r = p.js(js, raise_=False)
        f = None
        while time.time() - t0 < t and not f:
            p.js("document.querySelector('#eng-ask [data-a=server]')?.click()", raise_=False)      # («¿Dónde calculamos este avión?»: en el servidor)
            f = p.js(SACA, raise_=False)
            f = f if isinstance(f, list) else None
            time.sleep(.25)
        q = p.js("return window.__q.filter((x) => !/check/.test(x[0]))")
        R[k] = {"f": [[n, len(base64.b64decode(b)), huella(n, base64.b64decode(b))] for n, b in f or []], "q": sorted({(u, hashlib.sha1(json.dumps(json.loads(b), sort_keys=True).replace("Doble larguero", "Doble viga").encode()).hexdigest()) for u, b in q})}
        print("  ", k, [(n, s) for n, s, _ in R[k]["f"]] or ("NADA", r, p.js("return document.querySelector('#toasts').innerText")), f"{time.time() - t0:.0f} s", flush=True)
        p.js("document.querySelectorAll('dialog[open]').forEach((d) => d.close()); document.querySelector('#cm-ask')?.remove()")

    try:
        p.wait("document.documentElement.classList.contains('s-ready')", 60)
        p.js(HOOK)
        met = lambda m: (p.js(f"window.plane.method('{m}')" if m != "balsa" else "await new Promise((r) => { window.plane.balsa.pick(r); setTimeout(r, 1500); })", raise_=False), p.settle(1200), p.js("document.querySelectorAll('dialog[open]').forEach((d) => d.close())"))  # noqa: E731
        ui = lambda u: (p.js(f"document.querySelector('#ui-sw [data-ui={u}]').click()"), p.settle(600))  # noqa: E731
        for t in tipos:
            p.js(f"window.plane.chooseType('{t}')"); p.settle(1000); p.js("const i = document.querySelector('#d-name'); i.value = 'Prueba de archivos'; i.dispatchEvent(new Event('input')); i.dispatchEvent(new Event('change'))"); p.settle(300); ui("full")      # (el mismo nombre en las dos páginas: va escrito dentro de los archivos)
            if "impresora" in SOLO:
                p.js("localStorage.setItem('mech3d.plane.print', JSON.stringify({ prog: 'otro' }))")      # (las piezas sueltas: el proyecto .3mf lo mira impresion/test_impresion.py)
                met("print3d"); p.js("window.plane.stepId('print')"); p.settle(500)
                for f in ("stl", "step"):
                    baja(f"{t} impresora {f}", f"const s = document.querySelector('#exp-fmt'); s.value = '{f}'; s.dispatchEvent(new Event('change', {{ bubbles: true }})); document.querySelector('#step-body [data-act=export]').click()", 400)
                p.js("const s = document.querySelector('#exp-fmt'); s.value = 'stl'; s.dispatchEvent(new Event('change', { bubbles: true }))")
                ui("simple"); p.js("document.querySelector('.s-tabs [data-v=\"2\"]').click()"); p.settle(500)
                baja(f"{t} impresora simple", "document.querySelector('#simple [data-s=zip]').click()", 400); ui("full")
            if "foam" in SOLO:
                met("foamboard"); p.js("window.plane.stepId('foam-plans')"); p.settle(1500)
                for f in ("pdf", "guide", "svg", "dxf"):
                    baja(f"{t} foam {f}", f"document.querySelector('#step-body [data-fa={f}]').click()")
            if "laser" in SOLO:
                met("foamboard"); ui("simple"); p.js("document.querySelector('.s-tabs [data-v=\"2\"]').click()"); p.settle(400)
                p.js("document.querySelector('#simple [data-s=how][data-v=laser]').click()"); p.settle(1200)
                p.wait("!!document.querySelector('#simple [data-s=laser]:not(:disabled)')", 60)
                baja(f"{t} láser planchas", "document.querySelector('#simple [data-s=laser]').click()")
                baja(f"{t} láser prueba", "document.querySelector('#simple [data-lf=test]').click()")
                p.js("document.querySelector('#simple [data-s=how][data-v=pdf]').click()"); p.settle(500); ui("full")
            if "balsa" in SOLO:
                met("balsa")
                if p.js("return window.plane.method()") == "balsa":
                    p.js("window.plane.stepId('balsa-files')"); p.settle(1500); p.wait("!!window.plane.balsa.state().sheets", 60)
                    for f in ("svg", "dxf", "test", "plan", "templates"):
                        baja(f"{t} balsa {f}", f"const r = await window.plane.balsa.get('{f}'); return r")
                    ui("simple"); p.js("document.querySelector('.s-tabs [data-v=\"2\"]').click()"); p.settle(600)
                    baja(f"{t} balsa simple", "document.querySelector('#simple .s-foot .primary').click()"); ui("full")
            if "otros" in SOLO:
                met("print3d"); baja(f"{t} diseño", "document.querySelector('#f-download').click()", 20)
        p.pump()
        if p.errors or p.failed:
            print("   consola:", p.errors[:4], p.failed[:4])
    finally:
        p.close()
    return R


if __name__ == "__main__":
    tipos, mal, n = A[2:] or ["trainer", "twin_boom"], 0, 0
    a, b = [(print(u, flush=True), saca(u, tipos))[1] for u in A[:2]]
    for k, v in a.items():
        w = b.get(k, {"f": [], "q": []})
        if v["q"] != w["q"]:
            mal += 1
            print("PETICIÓN distinta:", k, [u for u, _ in v["q"]], [u for u, _ in w["q"]])
        for (na, sa, ha), (nb, sb, hb) in zip(v["f"], w["f"]):
            ha, hb = ({x.replace("doble_larguero", "doble_viga").replace("Doble_larguero", "Doble_viga"): y for x, y in h.items()} for h in (ha, hb))
            n += len(ha)
            d = [x for x in ha if ha[x] != hb.get(x)] + [x for x in hb if x not in ha]
            if d and "Doble" in na and v["q"] == w["q"]:                  # (el nombre va escrito dentro; lo que se pidió al servidor es lo mismo)
                print("  (sólo cambia el nombre del avión:", na, nb, len(d), "de", len(ha), "archivos)")
            elif d:
                mal += 1
                print("DISTINTO:", k, na, nb, sa, sb, d[:8])
        if len(v["f"]) != len(w["f"]) or not v["f"]:
            mal += 1
            print("NO BAJÓ:", k, len(v["f"]), len(w["f"]))
    print(f"{len(a)} descargas, {n} archivos dentro, {mal} mal")
    sys.exit(bool(mal))
