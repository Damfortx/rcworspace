"""El botón Compartir: Comunidad, Copiar enlace y Reddit (y, en el teléfono, el menú del propio teléfono).   python test_compartir.py http://127.0.0.1:PUERTO [carpeta para las fotos]"""
import base64
import os
import sys
import time
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from ui_cdp import Page  # noqa: E402

BASE = sys.argv[1].rstrip("/"); FOTOS = sys.argv[2] if len(sys.argv) > 2 else None; mal = []


def chk(ok, t, x=""):
    print("  ok " if ok else "  MAL", t, "" if ok else x, flush=True)
    if not ok: mal.append(t)


for nom, w, h, mov, lang, ui in (("pc_en", 1366, 768, False, "en", "full"), ("pc_es", 1366, 768, False, "es", "simple"), ("tel_en", 390, 844, True, "en", "simple"), ("tel_es", 360, 640, True, "es", "full")):
    print(nom, flush=True); p = Page(BASE + "/workshop#new=biplane", w, h, mobile=mov, lang=lang, ui=ui)
    try:
        js = lambda c: p.js("return (" + c + ")")
        p.wait("window.plane&&window.plane.ready()&&window.shared&&!document.querySelector('#b-share').hidden", 60); time.sleep(1.5)
        p.js("window.__c='';window.__n=null;navigator.clipboard.writeText=async(t)=>{window.__c=t};" + ("navigator.share=async(o)=>{window.__n=o};" if mov else "") + "return 1")
        abre = lambda: (p.js("document.querySelector('#b-share').click();return 1"), p.wait("!!document.querySelector('#h-compartir[open]')", 20), time.sleep(.4))
        abre()
        if FOTOS: open(f"{FOTOS}/{nom}.png", "wb").write(base64.b64decode(p.ws.call("Page.captureScreenshot", format="png")["result"]["data"]))
        f = js("[...document.querySelectorAll('#h-compartir [data-k]')].map(b=>{const r=b.getBoundingClientRect();return [b.dataset.k,b.querySelector('b').textContent,r.height,r.left>=0&&r.right<=innerWidth&&r.bottom<=innerHeight,getComputedStyle(b).display]})")
        chk([x[0] for x in f] == ["com", "cp", "rd"] + (["mas"] if mov else []), "opciones y orden", f)
        chk([x[1] for x in f][:3] == (["Community", "Copy link", "Reddit"] if lang == "en" else ["Comunidad", "Copiar enlace", "Reddit"]), "textos", f)
        chk(all(x[2] >= 44 and x[3] for x in f), "se ven enteras y se dejan tocar", f)
        r = js("(a=>[a.href,a.target,a.rel])(document.querySelector('#h-compartir [data-k=rd]'))"); q = parse_qs(urlparse(r[0]).query); u = q["url"][0]
        chk(r[0].startswith("https://www.reddit.com/submit?") and r[1] == "_blank" and "noopener" in r[2] and u.startswith(BASE + "/workshop#p=1.") and q["title"][0] == ("My RC plane: Biplane 1 m" if lang == "en" else "Mi avión RC: Biplano 1 m"), "enlace de Reddit", r)
        print("     ", q["title"][0], len(u), "letras de enlace", len(r[0]), "en total")
        p.js("document.querySelector('#h-compartir [data-k=cp]').click();return 1"); time.sleep(.3)
        chk(js("window.__c") == u, "copia el mismo enlace"); chk(js("document.querySelector('#h-compartir [data-k=cp] b').textContent") in ("Link copied", "Enlace copiado"), "dice que copió")
        time.sleep(1.2); chk(not js("!!document.querySelector('#h-compartir[open]')"), "se cierra sola")
        if mov:
            abre(); p.js("document.querySelector('#h-compartir [data-k=mas]').click();return 1"); time.sleep(.3); chk((js("window.__n") or {}).get("url") == u, "menú del teléfono")
        p.js("navigator.clipboard.writeText=async()=>{throw 1};document.execCommand=()=>false;return 1"); abre(); p.js("document.querySelector('#h-compartir [data-k=cp]').click();return 1"); time.sleep(.3)
        chk(js("(document.querySelector('#h-compartir input')||{}).value") == u, "sin permiso, deja el enlace a la vista"); p.js("document.querySelector('#h-compartir').close();return 1")
        abre(); p.js("document.querySelector('#h-compartir [data-k=com]').click();return 1")
        chk(p.wait("!document.querySelector('#h-compartir[open]')&&!!document.querySelector('dialog.sh-dlg[open] input[name=plane]')", 20), "Comunidad abre «publicar» (sin publicar nada)")
        p.pump(); e = [x for x in p.errors if "cloudflare" not in x]; chk(not e, "sin errores en la consola", e[:3])
    finally:
        p.close()
print("FALLOS:" if mal else "TODO BIEN", mal or ""); sys.exit(bool(mal))
