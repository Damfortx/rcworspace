"""Recorrido completo de un usuario en /avion con Chrome sin ventana y ratón de verdad, por varios tipos:
galería → «Usar este avión» → cambiar una parte → generar piezas → cada modo de vista → separar → exportar ZIP.
Uso: python3 test_v3_flow.py URL [--shots CARPETA] [tipo…]      (necesita un servidor propio; ~1–2 min por tipo)"""
import io
import os
import sys
import time
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ui_cdp import Page  # noqa: E402

# tipo → parte que se cambia: (cuadro, grupo, valor, comprobación en el diseño)
FLOW = {
    "biplane": ("engines", "cowl", "round", lambda d: d["fuselage"]["cowl"]["kind"] == "round"),
    "warbird": ("gear", "gear", "tricycle", lambda d: d["gear"]["kind"] == "tricycle"),
    "sailplane_t": ("tail", "tail", "cruciform", lambda d: d["tail"]["type"] == "cruciform"),
    "jet_edf": ("canopy", "canopy", "razorback", lambda d: d["fuselage"]["canopy"]["kind"] == "razorback"),
    "canard": ("form", "form", "round", lambda d: d["wing"]["tip"] == "round"),
    "twin": ("tail", "tail", "h", lambda d: d["tail"]["type"] == "h"),
    "seaplane": ("tail", "tail", "t", lambda d: d["tail"]["type"] == "t"),
    "triplane": ("tail", "tail", "conventional", lambda d: d["tail"]["type"] == "conventional"),
    "survey": ("gear", "gear", "skid", lambda d: d["gear"]["kind"] == "skid"),
    "delta_edf": None,
}
MODES = ["xray", "struct", "joints", "section", "layers", "bed", "solid"]

args = sys.argv[1:]
SH = None
if "--shots" in args:
    i = args.index("--shots")
    SH = args[i + 1]
    del args[i:i + 2]
    os.makedirs(SH, exist_ok=True)
URL = next((a for a in args if a.startswith("http")), "http://127.0.0.1:8036/avion")
TYPES = [a for a in args if not a.startswith("http")] or list(FLOW)
ok = 0
fails = []


def chk(c, msg):
    global ok
    if c:
        ok += 1
    else:
        fails.append(msg)
        print("  ✗", msg, flush=True)


def main():
    p = Page(URL, 1440, 860)
    shot = lambda n: p.shot(os.path.join(SH, n + ".png")) if SH else None
    # el ZIP se queda en memoria para poder mirarlo (sin escribir nada en Descargas)
    p.js("""window.__zip = null; const mk = URL.createObjectURL.bind(URL); URL.createObjectURL = (b) => { if (b && b.type === 'application/zip') b.arrayBuffer().then((a) => { const u = new Uint8Array(a); let s = ''; for (let i = 0; i < u.length; i += 32768) s += String.fromCharCode(...u.subarray(i, i + 32768)); window.__zip = btoa(s); }); return mk(b); };
            const ck = HTMLAnchorElement.prototype.click; HTMLAnchorElement.prototype.click = function () { if (!this.download) ck.call(this); };""")

    def calm():
        p.settle(150)
        p.wait("!window.plane.parts.busy()", 60)
        time.sleep(0.15)
    try:
        for t in TYPES:
            t0, n0 = time.time(), len(fails)
            p.js("window.plane.gallery.isOpen() && document.querySelector('#gal').close()")
            p.click("#b-gallery")
            chk(p.wait("document.querySelector('#gal').open", 5), f"{t}: abre la galería")
            p.wait("!window.plane.gallery.busy()", 90)
            p.click('#gal [data-cat="todos"]')
            p.click(f'.gc[data-id="{t}"]')
            p.wait(f"window.plane.gallery.state().sel === '{t}'", 5)
            time.sleep(0.4)
            p.click('#gal [data-g="use"]')
            if p.js("return !!document.querySelector('#gal [data-g=yes]') && document.querySelector('#gal').open"):
                p.click('#gal [data-g="yes"]')
            calm()
            d = p.js("return window.plane.design()")
            chk(d["assist"]["type"] == t, f"{t}: se carga")
            shot(f"{t}_1_previa")
            if FLOW.get(t):
                tile, g, v, f = FLOW[t]
                p.click(f'.ptile[data-part="{tile}"]')
                p.wait("!window.plane.parts.busy()", 60)
                p.click(f'.pcd[data-set="{g}"][data-val="{v}"]')
                calm()
                p.key("Escape")
                chk(f(p.js("return window.plane.design()")), f"{t}: parte {g} = {v}")
                w = [x["msg"][:90] for x in p.js("return window.plane.warnings()") if x["lvl"] == "warn"]
                chk(not w, f"{t}: con {g} = {v} sin avisos: {w}")
            p.js("window.__b = null; window.plane.build().then((r) => { window.__b = r; }, (e) => { window.__b = { err: String(e) }; })")
            p.wait("window.__b", 900)
            b = p.js("return window.__b") or {}
            chk(b.get("ok") and not b.get("not_fitting"), f"{t}: genera las piezas y caben: {str(b)[:200]}")
            chk(not b.get("warnings"), f"{t}: sin avisos del servidor: {b.get('warnings')}")
            chk(p.js("return window.plane.real()") is True, f"{t}: se ven las piezas reales")
            p.js("window.plane.view('iso')")
            time.sleep(1.2)
            shot(f"{t}_2_piezas")
            for m in MODES:
                p.click(f'#vmodes [data-mode="{m}"]')
                time.sleep(0.9)
                chk(p.js("return document.querySelector('#view').dataset.vmode") == m, f"{t}: modo {m}")
                if m != "solid":
                    shot(f"{t}_m_{m}")
            p.click("#v-explode")
            time.sleep(1.3)
            chk(p.js("return window.plane.explode()") is True, f"{t}: separa las piezas")
            shot(f"{t}_3_separado")
            p.click("#v-explode")
            time.sleep(0.8)
            p.js("window.__zip = null")
            p.click("#b-export-top")
            p.wait("window.__zip || !document.querySelector('#busy') || (document.querySelector('#busy').hidden && document.querySelector('.toast.err'))", 900)
            z = p.js("return window.__zip")
            if z:
                import base64
                names = zipfile.ZipFile(io.BytesIO(base64.b64decode(z))).namelist()
                chk(sum(n.endswith(".stl") for n in names) == b.get("pieces") and "LEEME.txt" in names, f"{t}: el ZIP trae un STL por pieza ({len(names)} archivos, {b.get('pieces')} piezas)")
            else:
                chk(False, f"{t}: no se descargó el ZIP")
            chk(not p.errors, f"{t}: errores en la consola: {p.errors[:3]}")
            chk(not p.failed, f"{t}: peticiones fallidas: {p.failed[:3]}")
            p.errors.clear()
            p.failed.clear()
            print(f"{'✓' if len(fails) == n0 else '✗'} {t}: {b.get('pieces')} piezas, {b.get('mass_g', 0):.0f} g, servidor {b.get('time_s')} s; recorrido {time.time() - t0:.0f} s", flush=True)
    finally:
        p.close()
    print(f"{ok} bien, {len(fails)} mal")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
